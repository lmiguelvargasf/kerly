import asyncio
import datetime
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from enum import StrEnum
from html.parser import HTMLParser

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from loguru import logger
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.venues.models import (
    MenuIngestionJobModel,
    MenuIngestionJobStatus,
)
from backend.apps.venues.services import MenuIngestionJobService
from backend.config.alchemy import alchemy_config
from backend.config.base import settings


class GeminiExtractModel(StrEnum):
    gemini_3_flash_preview = "gemini-3-flash-preview"
    gemini_2_5_flash = "gemini-2.5-flash"


GEMINI_MODELS = [model.value for model in GeminiExtractModel]
MAX_EXTRACT_ATTEMPTS = 5
SUPPORTED_CONTENT_TYPES = {"html", "pdf", "image"}


class ExtractedMenuItem(BaseModel):
    position: int = Field(ge=0)
    name: str
    description: str | None = None
    image_url: str | None = None
    price: str | None = None
    calories: int | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    categories: list[str] | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        return value.strip()


class ExtractedMenu(BaseModel):
    items: list[ExtractedMenuItem]
    warnings: list[str] | None = None
    confidence: float | None = None


class _HTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        chunk = " ".join(data.split())
        if chunk:
            self._parts.append(chunk)

    def text(self) -> str:
        return " ".join(self._parts)


@asynccontextmanager
async def _session_from(
    session: AsyncSession | None,
) -> AsyncIterator[AsyncSession]:
    if session is not None:
        yield session
        return
    async with alchemy_config.get_session() as new_session:
        yield new_session


def _decode_bytes(payload: bytes) -> str:
    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError:
        return payload.decode("latin-1", errors="replace")


def _extract_visible_text(payload: bytes) -> str:
    parser = _HTMLTextExtractor()
    parser.feed(_decode_bytes(payload))
    return parser.text()


def _detect_image_mime(payload: bytes) -> str:
    if payload.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if payload.startswith(b"RIFF") and len(payload) >= 12 and payload[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _build_contents(
    content_type: str,
    payload: bytes,
) -> list[str | types.Part]:
    prompt = """
Extract menu items from the content into JSON that matches the provided schema.

Include an item when it has a dish/drink name and (optionally) description and/or price.

Output requirements:

- Strictly follow schema; return JSON only.
- Maintain menu order; assign position sequentially starting at 0.
- Names: title-case or as shown; remove trailing dots and leader characters.
- Description: only what is written; no guessing.
- Nutrition: only populate calories/protein_g/carbs_g/fat_g if explicitly stated;
    otherwise null.
- Price: if a single price is shown, return it as a string numeric
    (e.g., "12.00" or "12"). If ambiguous/range/MP/multiple sizes, set price null
    and add a warning with the raw text.
- Categories: if the menu has headings/sections, add the current heading(s) as
    categories for each item under it.

Exclude non-menu text (hours, location, story/about, reviews, policies).
"""
    if content_type == "html":
        return [prompt, _extract_visible_text(payload)]
    if content_type == "pdf":
        return [
            prompt,
            types.Part.from_bytes(data=payload, mime_type="application/pdf"),
        ]
    image_mime = _detect_image_mime(payload)
    return [
        prompt,
        types.Part.from_bytes(data=payload, mime_type=image_mime),
    ]


def _normalize_menu(menu: ExtractedMenu) -> ExtractedMenu:
    cleaned = [item for item in menu.items if item.name.strip()]
    for index, item in enumerate(cleaned):
        item.position = index
    warnings = list(menu.warnings or [])
    if not cleaned:
        if "no_items_extracted" not in warnings:
            warnings.append("no_items_extracted")
        confidence = 0.0
    else:
        confidence = menu.confidence if menu.confidence is not None else 0.7
    return ExtractedMenu(
        items=cleaned,
        warnings=warnings,
        confidence=confidence,
    )


def _is_rate_limit_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code == 429:
        return True
    return "RESOURCE_EXHAUSTED" in str(exc) or "429" in str(exc)


async def _generate_extraction(
    *,
    client: genai.Client,
    content_type: str,
    payload: bytes,
    model: str,
) -> ExtractedMenu:
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=ExtractedMenu,
    )
    contents = _build_contents(content_type, payload)
    response = await asyncio.to_thread(
        client.models.generate_content,
        model=model,
        contents=contents,
        config=config,
    )
    parsed = response.parsed
    if isinstance(parsed, ExtractedMenu):
        return _normalize_menu(parsed)
    return _normalize_menu(ExtractedMenu.model_validate(parsed))


async def extract_menu_items(
    job_id: int,
    *,
    client: genai.Client | None = None,
    session: AsyncSession | None = None,
) -> MenuIngestionJobModel:
    async with _session_from(session) as db_session:
        service = MenuIngestionJobService(db_session)
        job = await service.get(job_id)
        if job.status == MenuIngestionJobStatus.extracted:
            logger.info("Menu extraction job {} already extracted; skipping", job_id)
            return job
        if job.extract_attempts >= MAX_EXTRACT_ATTEMPTS:
            logger.warning("Menu extraction job {} exceeded max attempts", job_id)
            return job
        if job.status not in {
            MenuIngestionJobStatus.fetched,
            MenuIngestionJobStatus.failed_extract,
        }:
            logger.info(
                "Menu extraction job {} has status {}; skipping",
                job_id,
                job.status.name,
            )
            return job

        content_type = job.content_type_detected
        if not content_type or content_type not in SUPPORTED_CONTENT_TYPES:
            job.status = MenuIngestionJobStatus.failed_extract
            job.last_error = f"unsupported_content_type:{content_type}"
            await service.repository.session.commit()
            return job
        if job.content_blob is None:
            job.status = MenuIngestionJobStatus.failed_extract
            job.last_error = "missing_content_blob"
            await service.repository.session.commit()
            return job

        job.status = MenuIngestionJobStatus.extracting
        job.extract_attempts = (job.extract_attempts or 0) + 1
        job.last_error = None
        await service.repository.session.commit()

        active_client = client or genai.Client(api_key=settings.gemini_api_key)
        logger.info(
            "Starting menu extraction job {} content_type={} models={}",
            job.id,
            content_type,
            ",".join(GEMINI_MODELS),
        )

        extracted: ExtractedMenu | None = None
        for index, model in enumerate(GEMINI_MODELS):
            job.extract_model = model
            logger.info(
                "Attempting menu extraction job {} with model {}",
                job.id,
                model,
            )
            try:
                extracted = await _generate_extraction(
                    client=active_client,
                    content_type=content_type,
                    payload=job.content_blob,
                    model=model,
                )
                break
            except genai_errors.ClientError as exc:
                if _is_rate_limit_error(exc):
                    if index < len(GEMINI_MODELS) - 1:
                        logger.warning(
                            "Menu extraction job {} rate limited on {}; "
                            "trying next model",
                            job.id,
                            model,
                        )
                        continue
                    logger.warning(
                        "Menu extraction job {} rate limited; halting retries",
                        job.id,
                    )
                    job.status = MenuIngestionJobStatus.failed_extract
                    job.last_error = "extract_rate_limited"
                    await service.repository.session.commit()
                    return job
                logger.exception("Menu extraction job {} failed", job.id)
                job.status = MenuIngestionJobStatus.failed_extract
                job.last_error = f"extract_error:{exc.__class__.__name__}"
                await service.repository.session.commit()
                return job
            except Exception as exc:  # noqa: BLE001
                logger.exception("Menu extraction job {} failed", job.id)
                job.status = MenuIngestionJobStatus.failed_extract
                job.last_error = f"extract_error:{exc.__class__.__name__}"
                await service.repository.session.commit()
                return job

        if extracted is None:
            job.status = MenuIngestionJobStatus.failed_extract
            job.last_error = "extract_error:unknown"
            await service.repository.session.commit()
            return job

        job.status = MenuIngestionJobStatus.extracted
        job.extracted_payload = extracted.model_dump(mode="json")
        job.extracted_at = datetime.datetime.now(datetime.UTC)
        job.last_error = None
        await service.repository.session.commit()
        return job
