import asyncio
import datetime
import hashlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from urllib.parse import urlparse, urlunparse

import httpx
from litestar.status_codes import (
    HTTP_429_TOO_MANY_REQUESTS,
    HTTP_500_INTERNAL_SERVER_ERROR,
    HTTP_502_BAD_GATEWAY,
    HTTP_503_SERVICE_UNAVAILABLE,
    HTTP_504_GATEWAY_TIMEOUT,
)
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.venues.models import (
    MenuIngestionJobModel,
    MenuIngestionJobStatus,
)
from backend.apps.venues.services import MenuIngestionJobService
from backend.config.alchemy import alchemy_config

MAX_CONTENT_BYTES = 20 * 1024 * 1024


RETRYABLE_STATUS_CODES = {
    HTTP_429_TOO_MANY_REQUESTS,
    HTTP_500_INTERNAL_SERVER_ERROR,
    HTTP_502_BAD_GATEWAY,
    HTTP_503_SERVICE_UNAVAILABLE,
    HTTP_504_GATEWAY_TIMEOUT,
}


@dataclass(frozen=True)
class FetchSettings:
    timeout: httpx.Timeout = field(
        default_factory=lambda: httpx.Timeout(timeout=5.0, read=30.0)
    )
    max_bytes: int = MAX_CONTENT_BYTES
    chunk_size: int = 32 * 1024
    max_retries: int = 2
    backoff_base_seconds: float = 0.5


class SizeCapExceededError(Exception):
    """Raised when the download exceeds the configured byte cap."""

    def __init__(self, max_bytes: int) -> None:
        super().__init__(f"exceeded {max_bytes} bytes")


class FetchSuccess:
    __slots__ = (
        "content_blob",
        "content_bytes",
        "content_sha256",
        "content_type_detected",
        "final_url",
        "http_status",
    )

    def __init__(
        self,
        content_blob: bytes,
        content_sha256: str,
        content_bytes: int,
        content_type_detected: str,
        final_url: str,
        http_status: int,
    ) -> None:
        self.content_blob = content_blob
        self.content_sha256 = content_sha256
        self.content_bytes = content_bytes
        self.content_type_detected = content_type_detected
        self.final_url = final_url
        self.http_status = http_status


class UnsupportedMenuUrlSchemeError(ValueError):
    def __init__(self, scheme: str) -> None:
        super().__init__(f"unsupported scheme '{scheme}'")


class MissingMenuUrlHostError(ValueError):
    def __init__(self) -> None:
        super().__init__("URL is missing a host")


def normalize_url(url: str) -> str:
    """Ensure the menu URL is HTTP(S) and strip fragments."""
    trimmed = url.strip()
    parsed = urlparse(trimmed)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise UnsupportedMenuUrlSchemeError(parsed.scheme)
    if not parsed.netloc:
        raise MissingMenuUrlHostError
    cleaned = parsed._replace(fragment="")
    return urlunparse(cleaned)


def sniff_kind(content_type_header: str | None, preview_bytes: bytes) -> str:
    """Detect the artifact kind via header or magic bytes."""
    if content_type_header:
        mimetype = content_type_header.split(";", 1)[0].strip().lower()
        if mimetype in {"text/html", "application/xhtml+xml"}:
            return "html"
        if mimetype == "application/pdf":
            return "pdf"
        if mimetype.startswith("image/"):
            return "image"

    if preview_bytes.startswith(b"%PDF-"):
        return "pdf"
    if preview_bytes.startswith(b"\xff\xd8\xff"):
        return "image"
    if preview_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image"
    if (
        preview_bytes.startswith(b"RIFF")
        and len(preview_bytes) >= 12
        and preview_bytes[8:12] == b"WEBP"
    ):
        return "image"

    return "unknown"


@asynccontextmanager
async def _session_from(
    session: AsyncSession | None,
) -> AsyncIterator[AsyncSession]:
    if session is not None:
        yield session
        return
    async with alchemy_config.get_session() as new_session:
        yield new_session


@asynccontextmanager
async def _client_context(
    client: httpx.AsyncClient | None,
    client_timeout: httpx.Timeout,
) -> AsyncIterator[httpx.AsyncClient]:
    if client is not None:
        yield client
        return
    async with httpx.AsyncClient(
        timeout=client_timeout, follow_redirects=True
    ) as new_client:
        yield new_client


async def _download_artifact(
    client: httpx.AsyncClient,
    url: str,
    settings: FetchSettings,
) -> FetchSuccess:
    async with client.stream("GET", url) as response:
        response.raise_for_status()
        digest = hashlib.sha256()
        content = bytearray()
        preview = bytearray()
        async for chunk in response.aiter_bytes(settings.chunk_size):
            digest.update(chunk)
            content.extend(chunk)
            if len(preview) < 16:
                preview.extend(chunk[: 16 - len(preview)])
            if len(content) > settings.max_bytes:
                raise SizeCapExceededError(settings.max_bytes)
        kind = sniff_kind(response.headers.get("content-type"), bytes(preview))
        return FetchSuccess(
            content_blob=bytes(content),
            content_sha256=digest.hexdigest(),
            content_bytes=len(content),
            content_type_detected=kind,
            final_url=str(response.url),
            http_status=response.status_code,
        )


async def fetch_menu_ingestion_job(
    job_id: int,
    *,
    settings: FetchSettings | None = None,
    client: httpx.AsyncClient | None = None,
    session: AsyncSession | None = None,
) -> MenuIngestionJobModel:
    settings = settings or FetchSettings()

    async with _session_from(session) as db_session:
        service = MenuIngestionJobService(db_session)
        job = await service.get(job_id)
        if job.status == MenuIngestionJobStatus.fetched:
            logger.info("Menu ingestion job {} already fetched; skipping", job_id)
            return job
        attempts = 0
        success: FetchSuccess | None = None
        last_error: str | None = None
        final_url: str | None = job.menu_url
        http_status: int | None = None

        normalized_url: str | None = None
        try:
            normalized_url = normalize_url(job.menu_url)
        except ValueError as exc:
            last_error = f"normalize_url:{exc}"
        else:
            final_url = normalized_url
            job.status = MenuIngestionJobStatus.fetching
            await service.repository.session.commit()

            async with _client_context(client, settings.timeout) as active_client:
                for attempt in range(1, settings.max_retries + 2):
                    attempts = attempt
                    try:
                        success = await _download_artifact(
                            active_client, normalized_url, settings
                        )
                        final_url = success.final_url
                        http_status = success.http_status
                        last_error = None
                        break
                    except SizeCapExceededError:
                        last_error = "size_cap_exceeded"
                        final_url = final_url or normalized_url
                        http_status = None
                        success = None
                        break
                    except httpx.HTTPStatusError as exc:
                        status_code = exc.response.status_code
                        last_error = f"http_status_{status_code}"
                        final_url = str(exc.response.url)
                        http_status = status_code
                        if (
                            status_code not in RETRYABLE_STATUS_CODES
                            or attempt > settings.max_retries
                        ):
                            break
                    except httpx.RequestError as exc:
                        last_error = f"request_error_{exc.__class__.__name__}"
                        final_url = (
                            str(exc.request.url) if exc.request else normalized_url
                        )
                        http_status = None
                        if attempt > settings.max_retries:
                            break
                    await asyncio.sleep(
                        settings.backoff_base_seconds * (2 ** (attempt - 1))
                    )

        job.status = (
            MenuIngestionJobStatus.fetched
            if success is not None
            else MenuIngestionJobStatus.failed
        )
        job.fetch_attempts = (job.fetch_attempts or 0) + attempts
        job.final_url = final_url
        job.http_status = http_status
        job.content_type_detected = success.content_type_detected if success else None
        job.content_bytes = success.content_bytes if success else None
        job.content_blob = success.content_blob if success else None
        job.content_sha256 = success.content_sha256 if success else None
        job.fetched_at = datetime.datetime.now(datetime.UTC) if success else None
        job.last_error = last_error
        await service.repository.session.commit()
        return job
