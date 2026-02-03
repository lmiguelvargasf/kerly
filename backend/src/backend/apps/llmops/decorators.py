import contextlib
import functools
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, ParamSpec, TypedDict, TypeVar, cast

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.llmops.models import RunStatus
from backend.apps.llmops.services import create_run

P = ParamSpec("P")
R = TypeVar("R")


class TraceRunKwargs(TypedDict, total=False):
    session: AsyncSession | None
    job_id: int | None
    model: str
    attempt: int
    content_type: str | None
    client: object


def trace_run(
    agent_name: str,
    agent_version: int,
    stage: str = "default",
    job_type: str = "default",
) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    def decorator(func: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @functools.wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            # Extract arguments expected for logging.
            # We use a cast to tell the type checker to treat kwargs as having
            # these potential keys. The actual runtime validation happens when
            # the decorated function consumes the arguments (or fails here).
            params = cast(TraceRunKwargs, kwargs)
            session = params.get("session")
            job_id = params.get("job_id")
            model = params.get("model", "unknown")
            attempt = params.get("attempt", 1)
            content_type = params.get("content_type")

            if not session or not job_id:
                # If we don't have a session or job_id, we can't log the run properly.
                # Just execute the function.
                return await func(*args, **kwargs)

            start_time = time.time()
            status = RunStatus.SUCCESS
            error_message: str | None = None
            result: Any = None
            output_json: dict[str, Any] | None = None
            confidence: float | None = None
            input_json: dict[str, Any] | None = None
            if content_type:
                input_json = {"content_type": content_type}
            else:
                input_json = _build_input_json(kwargs)

            try:
                result = await func(*args, **kwargs)
                if isinstance(result, BaseModel):
                    output_json = result.model_dump(mode="json")
                    confidence = getattr(result, "confidence", None)
                elif isinstance(result, dict):
                    output_json = cast(dict[str, Any], result)
                    confidence = output_json.get("confidence")
                elif isinstance(result, tuple) and result:
                    primary = result[0]
                    if isinstance(primary, BaseModel):
                        output_json = primary.model_dump(mode="json")
                        confidence = getattr(primary, "confidence", None)
                    elif isinstance(primary, dict):
                        output_json = cast(dict[str, Any], primary)
                        confidence = output_json.get("confidence")
                    if len(result) > 1 and isinstance(result[1], str):
                        model = result[1]
            except Exception as exc:
                status = RunStatus.ERROR
                error_message = f"{exc.__class__.__name__}: {exc!s}"
                raise
            finally:
                latency_ms = int((time.time() - start_time) * 1000)
                with contextlib.suppress(Exception):
                    await create_run(
                        session,
                        job_type=job_type,
                        job_id=job_id,
                        stage=stage,
                        attempt=attempt,
                        model=model,
                        input_json=input_json,
                        output_json=output_json,
                        latency_ms=latency_ms,
                        status=status,
                        error_message=error_message,
                        confidence=confidence,
                    )

            return result

        return wrapper

    return decorator


def _build_input_json(kwargs: Mapping[str, object]) -> dict[str, object] | None:
    excluded = {"session", "client", "prompt", "model"}
    payload: dict[str, object] = {}
    for key, value in kwargs.items():
        if key in excluded or value is None:
            continue
        if _is_jsonable(value):
            payload[key] = value
    return payload or None


def _is_jsonable(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, (str, int, float, bool)):
        return True
    if isinstance(value, list):
        return all(_is_jsonable(item) for item in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _is_jsonable(v) for k, v in value.items())
    return False
