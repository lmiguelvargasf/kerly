import asyncio
from html.parser import HTMLParser

from google import genai
from google.genai import types
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.llmops.decorators import trace_run
from backend.apps.llmops.models import PromptModel
from backend.apps.llmops.services import get_prompt
from backend.apps.venues.agent.constants import AGENT_NAME, AGENT_VERSION
from backend.apps.venues.agent.schema import ExtractedMenu
from backend.apps.venues.session import session_from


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
    prompt: str,
) -> list[str | types.Part]:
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


@trace_run(
    agent_name=AGENT_NAME,
    agent_version=AGENT_VERSION,
    stage="extract",
    job_type="menu_ingestion_job",
)
async def extract_menu_from_content(
    *,
    client: genai.Client,
    content_type: str,
    payload: bytes,
    model: str,
    session: AsyncSession | None = None,
    job_id: int | None = None,
    attempt: int = 1,
    prompt_model: PromptModel | None = None,
) -> ExtractedMenu:
    if prompt_model is None:
        async with session_from(session) as db_session:
            prompt_model = await get_prompt(
                db_session,
                agent_name=AGENT_NAME,
                version=AGENT_VERSION,
            )
    prompt_text = prompt_model.content

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=ExtractedMenu,
    )
    contents = _build_contents(content_type, payload, prompt_text)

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
