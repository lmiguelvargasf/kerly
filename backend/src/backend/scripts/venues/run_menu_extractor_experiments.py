"""Run menu extractor experiments against the latest URL-resolved menu sync jobs."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from google.genai.interactions import ThinkingLevel
from loguru import logger
from sqlalchemy import select

from backend.ai.constants import GeminiModel
from backend.apps.venues.agents.menu_extractor.agent import (
    MenuExtractionInput,
    MenuExtractorAgent,
    MenuExtractorConfig,
)
from backend.apps.venues.models import MenuSyncJobModel, MenuSyncStatus
from backend.db.session import get_session

DEFAULT_VENUE_IDS = [
    1,
    2,
    7,
    8,
    12,
    16,
    22,
    24,
    35,
    47,
    57,
    90,
    7723,
    19730,
    1032,
    190,
    3427,
    9607,
]
DEFAULT_THINKING_LEVELS: tuple[ThinkingLevel, ThinkingLevel] = ("low", "minimal")
DEFAULT_MODEL = GeminiModel.GEMINI_3_FLASH_PREVIEW.value
DEFAULT_CONCURRENCY = 5

BASE_EXPERIMENTS: list[tuple[str, float, float]] = [
    ("A", 0.1, 0.8),
    ("B", 0.1, 0.9),
    ("C", 0.2, 0.8),
    ("D", 0.2, 0.9),
    ("E", 0.35, 0.8),
    ("F", 0.35, 0.9),
]


class InvalidVenueIdsError(SystemExit):
    def __init__(self, value: str) -> None:
        super().__init__(f"Invalid venue id '{value}'. Use comma-separated integers.")


@dataclass(frozen=True, slots=True)
class ExperimentConfig:
    name: str
    temperature: float
    top_p: float
    thinking_level: ThinkingLevel
    model: str

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "model": self.model,
            "temperature": self.temperature,
            "top_p": self.top_p,
            "thinking_level": self.thinking_level,
        }


@dataclass(frozen=True, slots=True)
class JobInfo:
    id: int
    final_url: str
    url_validated_at: datetime | None


def _parse_venue_ids(raw_value: str | None) -> list[int]:
    if not raw_value:
        return list(DEFAULT_VENUE_IDS)
    ids: list[int] = []
    for raw in raw_value.split(","):
        value = raw.strip()
        if not value:
            continue
        try:
            ids.append(int(value))
        except ValueError as exc:
            raise InvalidVenueIdsError(value) from exc
    return ids or list(DEFAULT_VENUE_IDS)


def _build_experiment_configs() -> list[ExperimentConfig]:
    configs: list[ExperimentConfig] = []
    for name, temperature, top_p in BASE_EXPERIMENTS:
        for thinking_level in DEFAULT_THINKING_LEVELS:
            configs.append(
                ExperimentConfig(
                    name=f"{name}_{thinking_level}",
                    temperature=temperature,
                    top_p=top_p,
                    thinking_level=thinking_level,
                    model=DEFAULT_MODEL,
                )
            )
    return configs


def _slugify(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in value)


def _run_agent_sync(
    *,
    config: ExperimentConfig,
    menu_url: str,
    include_raw: bool,
) -> dict[str, object]:
    agent = MenuExtractorAgent(
        config=MenuExtractorConfig(
            model=config.model,
            temperature=config.temperature,
            top_p=config.top_p,
            thinking_level=config.thinking_level,
        )
    )
    menu = asyncio.run(agent.resolve(MenuExtractionInput(menu_url=menu_url)))
    payload: dict[str, object] = {
        "menu": menu.model_dump(mode="json"),
        "llm_latency_ms": agent.last_interaction_latency_ms,
        "initial_input": agent.initial_input,
    }
    if include_raw:
        payload["raw_response"] = (
            agent.last_interaction.to_dict() if agent.last_interaction else None
        )
    return payload


async def _run_experiment(
    *,
    venue_id: int,
    job: JobInfo | None,
    config: ExperimentConfig,
    include_raw: bool,
    semaphore: asyncio.Semaphore,
) -> dict[str, object]:
    if job is None or not job.final_url:
        return {
            "config_name": config.name,
            "venue_id": venue_id,
            "job_id": None,
            "menu_url": None,
            "status": "skipped",
            "reason": "no_url_resolved_job",
        }

    async with semaphore:
        started_at = datetime.now(UTC)
        timer_start = time.perf_counter()
        try:
            payload = await asyncio.to_thread(
                _run_agent_sync,
                config=config,
                menu_url=job.final_url,
                include_raw=include_raw,
            )
            menu_payload_raw = payload.get("menu")
            menu_payload: dict[str, object] = {}
            if isinstance(menu_payload_raw, dict):
                menu_payload = cast(dict[str, object], menu_payload_raw)
            items_raw = menu_payload.get("items")
            items: list[dict[str, Any]] = []
            if isinstance(items_raw, list):
                items = [
                    cast(dict[str, Any], item)
                    for item in items_raw
                    if isinstance(item, dict)
                ]
            warnings_raw = menu_payload.get("warnings")
            warnings = warnings_raw if isinstance(warnings_raw, list) else None
            confidence_raw = menu_payload.get("confidence")
            confidence = (
                float(confidence_raw)
                if isinstance(confidence_raw, (int, float))
                else None
            )
            item_count = len(items)
            items_with_price = sum(1 for item in items if item.get("price") is not None)
            items_with_description = sum(1 for item in items if item.get("description"))
            items_with_categories = sum(1 for item in items if item.get("categories"))
            items_with_macros = sum(
                1
                for item in items
                if item.get("calories") is not None
                and item.get("protein_g") is not None
                and item.get("carbs_g") is not None
                and item.get("fat_g") is not None
            )
            denominator = item_count or 1
            result: dict[str, object] = {
                "config_name": config.name,
                "venue_id": venue_id,
                "job_id": job.id,
                "menu_url": job.final_url,
                "url_validated_at": (
                    job.url_validated_at.isoformat()
                    if job.url_validated_at is not None
                    else None
                ),
                "status": "ok",
                "started_at": started_at.isoformat(),
                "duration_ms": int((time.perf_counter() - timer_start) * 1000),
                "llm_latency_ms": payload.get("llm_latency_ms"),
                "initial_input": payload.get("initial_input"),
                "menu": menu_payload,
                "item_count": item_count,
                "items_with_price": items_with_price,
                "items_with_price_ratio": items_with_price / denominator,
                "items_with_description": items_with_description,
                "items_with_description_ratio": items_with_description / denominator,
                "items_with_categories": items_with_categories,
                "items_with_categories_ratio": items_with_categories / denominator,
                "items_with_macros": items_with_macros,
                "items_with_macros_ratio": items_with_macros / denominator,
                "warnings": warnings,
                "confidence": confidence,
                "raw_response": payload.get("raw_response"),
            }
        except Exception as exc:  # noqa: BLE001
            logger.exception(
                "Menu extraction failed for venue {} (config={})",
                venue_id,
                config.name,
            )
            return {
                "config_name": config.name,
                "venue_id": venue_id,
                "job_id": job.id,
                "menu_url": job.final_url,
                "status": "error",
                "started_at": started_at.isoformat(),
                "duration_ms": int((time.perf_counter() - timer_start) * 1000),
                "error_type": exc.__class__.__name__,
                "error": str(exc),
            }
        else:
            return result


def _summarize_results(results: list[dict[str, object]]) -> dict[str, object]:
    total = len(results)
    successes = [r for r in results if r.get("status") == "ok"]
    skipped = [r for r in results if r.get("status") == "skipped"]
    errors = [r for r in results if r.get("status") == "error"]
    error_types: dict[str, int] = {}
    for err in errors:
        error_type_raw = err.get("error_type")
        error_type = (
            error_type_raw if isinstance(error_type_raw, str) else "UnknownError"
        )
        error_types[error_type] = error_types.get(error_type, 0) + 1

    item_counts = [r.get("item_count", 0) for r in successes]
    confidences = [
        r.get("confidence") for r in successes if r.get("confidence") is not None
    ]
    warnings_count = sum(1 for r in successes if r.get("warnings"))
    empty_menus = sum(1 for r in successes if r.get("item_count") == 0)
    durations = [r.get("duration_ms", 0) for r in successes]
    avg_duration_ms = sum(durations) / len(durations) if durations else 0.0

    price_ratios = [
        r.get("items_with_price_ratio", 0.0)
        for r in successes
        if "items_with_price_ratio" in r
    ]
    description_ratios = [
        r.get("items_with_description_ratio", 0.0)
        for r in successes
        if "items_with_description_ratio" in r
    ]
    categories_ratios = [
        r.get("items_with_categories_ratio", 0.0)
        for r in successes
        if "items_with_categories_ratio" in r
    ]
    macros_ratios = [
        r.get("items_with_macros_ratio", 0.0)
        for r in successes
        if "items_with_macros_ratio" in r
    ]

    avg_items = sum(item_counts) / len(item_counts) if item_counts else 0.0
    avg_confidence = sum(confidences) / len(confidences) if confidences else None

    return {
        "total": total,
        "successes": len(successes),
        "skipped": len(skipped),
        "errors": len(errors),
        "avg_items": avg_items,
        "avg_duration_ms": avg_duration_ms,
        "avg_confidence": avg_confidence,
        "avg_items_with_price_ratio": (
            sum(price_ratios) / len(price_ratios) if price_ratios else 0.0
        ),
        "avg_items_with_description_ratio": (
            sum(description_ratios) / len(description_ratios)
            if description_ratios
            else 0.0
        ),
        "avg_items_with_categories_ratio": (
            sum(categories_ratios) / len(categories_ratios)
            if categories_ratios
            else 0.0
        ),
        "avg_items_with_macros_ratio": (
            sum(macros_ratios) / len(macros_ratios) if macros_ratios else 0.0
        ),
        "warnings_count": warnings_count,
        "empty_menus": empty_menus,
        "error_types": error_types,
        "error_samples": [err.get("error") for err in errors[:5]],
    }


def _default_output_dir() -> Path:
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%SZ")
    return (
        Path(__file__).resolve().parent
        / "outputs"
        / "menu_extractor_experiments"
        / timestamp
    )


def _write_outputs(
    *,
    output_dir: Path,
    configs: list[ExperimentConfig],
    venue_ids: list[int],
    results_by_config: dict[str, list[dict[str, object]]],
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    config_index = {config.name: config.to_dict() for config in configs}

    for config in configs:
        filename = f"{_slugify(config.name)}.json"
        payload = {
            "config": config.to_dict(),
            "results": results_by_config[config.name],
        }
        (output_dir / filename).write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )

    summary = {
        "generated_at": datetime.now(UTC).isoformat(),
        "venue_ids": venue_ids,
        "model": configs[0].model if configs else None,
        "configs": list(config_index.values()),
        "results": {
            name: _summarize_results(items) for name, items in results_by_config.items()
        },
        "files": {name: f"{_slugify(name)}.json" for name in results_by_config},
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )


async def _dispatch_all(
    *,
    venue_ids: list[int],
    configs: list[ExperimentConfig],
    concurrency: int,
    include_raw: bool,
    output_dir: Path,
) -> None:
    logger.info(
        "Starting menu extractor experiments: venues={} configs={} concurrency={}",
        len(venue_ids),
        len(configs),
        concurrency,
    )

    venue_jobs: dict[int, JobInfo | None] = {}
    async with get_session(None) as session:
        for venue_id in venue_ids:
            stmt = (
                select(MenuSyncJobModel)
                .where(MenuSyncJobModel.venue_id == venue_id)
                .where(MenuSyncJobModel.status == MenuSyncStatus.URL_RESOLVED)
                .order_by(
                    MenuSyncJobModel.url_validated_at.desc().nullslast(),
                    MenuSyncJobModel.created_at.desc(),
                )
                .limit(1)
            )
            result = await session.execute(stmt)
            job = result.scalar_one_or_none()
            if job is None:
                logger.warning(
                    "No URL-resolved menu sync job found for venue {}; skipping",
                    venue_id,
                )
                venue_jobs[venue_id] = None
                continue
            if not job.final_url:
                logger.warning(
                    "Menu sync job {} missing final_url for venue {}; skipping",
                    job.id,
                    venue_id,
                )
                venue_jobs[venue_id] = None
                continue
            venue_jobs[venue_id] = JobInfo(
                id=job.id,
                final_url=job.final_url,
                url_validated_at=job.url_validated_at,
            )

    semaphore = asyncio.Semaphore(concurrency)
    total_tasks = len(venue_jobs) * len(configs)
    progress: dict[str, int] = {"done": 0}
    progress_lock = asyncio.Lock()

    async def _run_with_progress(
        *,
        task_index: int,
        venue_id: int,
        job: JobInfo | None,
        config: ExperimentConfig,
    ) -> dict[str, object]:
        logger.info(
            "Starting run {}/{} config={} venue={}",
            task_index + 1,
            total_tasks,
            config.name,
            venue_id,
        )
        result = await _run_experiment(
            venue_id=venue_id,
            job=job,
            config=config,
            include_raw=include_raw,
            semaphore=semaphore,
        )
        async with progress_lock:
            progress["done"] += 1
            done = progress["done"]
        logger.info(
            "Finished run {}/{} config={} venue={} status={}",
            done,
            total_tasks,
            result.get("config_name"),
            result.get("venue_id"),
            result.get("status"),
        )
        return result

    tasks: list[asyncio.Task[dict[str, object]]] = []
    task_index = 0
    for venue_id, job in venue_jobs.items():
        for config in configs:
            tasks.append(
                asyncio.create_task(
                    _run_with_progress(
                        task_index=task_index,
                        venue_id=venue_id,
                        job=job,
                        config=config,
                    )
                )
            )
            task_index += 1

    results = await asyncio.gather(*tasks)
    results_by_config: dict[str, list[dict[str, object]]] = {
        config.name: [] for config in configs
    }
    for result in results:
        config_name_raw = result.get("config_name")
        if not isinstance(config_name_raw, str):
            logger.warning(
                "Skipping result with invalid config_name: {}", config_name_raw
            )
            continue
        if config_name_raw not in results_by_config:
            logger.warning("Skipping result for unknown config {}", config_name_raw)
            continue
        results_by_config[config_name_raw].append(result)

    await asyncio.to_thread(
        _write_outputs,
        output_dir=output_dir,
        configs=configs,
        venue_ids=venue_ids,
        results_by_config=results_by_config,
    )

    logger.info("Experiment results written to {}", output_dir)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run menu extractor experiments against URL-resolved menu sync jobs."
        )
    )
    parser.add_argument(
        "--venue-ids",
        type=str,
        default=None,
        help="Comma-separated list of venue IDs. Defaults to the preset list.",
    )
    parser.add_argument(
        "--include-raw",
        action="store_true",
        help="Include raw LLM response payloads in the output JSON.",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Output directory for experiment results (defaults to timestamped path).",
    )
    args = parser.parse_args()

    try:
        venue_ids = _parse_venue_ids(args.venue_ids)
        configs = _build_experiment_configs()
        output_dir = (
            Path(args.output_dir).expanduser().resolve()
            if args.output_dir
            else _default_output_dir()
        )
        asyncio.run(
            _dispatch_all(
                venue_ids=venue_ids,
                configs=configs,
                concurrency=DEFAULT_CONCURRENCY,
                include_raw=args.include_raw,
                output_dir=output_dir,
            )
        )
    except Exception as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
