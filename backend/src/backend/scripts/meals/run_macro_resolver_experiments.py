"""Run macro resolver experiments for a set of menu item IDs."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, cast

from google.genai.interactions import ThinkingLevel
from loguru import logger
from sqlalchemy import select

from backend.ai.constants import GeminiModel
from backend.apps.meals.agents.macro_resolver.agent import (
    MacroResolverAgent,
    MacroResolverConfig,
    MacroResolverInput,
)
from backend.apps.venues.models import MenuItemModel, VenueModel
from backend.db.session import get_session

DEFAULT_MENU_ITEM_IDS = [184, 2652, 7608]
DEFAULT_THINKING_LEVELS: tuple[ThinkingLevel, ThinkingLevel] = ("low", "medium")
DEFAULT_MODELS = (
    GeminiModel.GEMINI_3_FLASH_PREVIEW.value,
    GeminiModel.GEMINI_3_PRO_PREVIEW.value,
)
DEFAULT_CONCURRENCY = 5

BASE_EXPERIMENTS: list[tuple[str, float, float]] = [
    ("A", 0.1, 0.8),
    ("B", 0.1, 0.9),
    ("C", 0.2, 0.8),
    ("D", 0.2, 0.9),
    ("E", 0.35, 0.8),
    ("F", 0.35, 0.9),
]


class InvalidMenuItemIdsError(SystemExit):
    def __init__(self, value: str) -> None:
        super().__init__(
            f"Invalid menu item id '{value}'. Use comma-separated integers."
        )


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
class MenuItemInfo:
    id: int
    name: str
    description: str
    venue_name: str | None
    venue_address: str | None


def _parse_menu_item_ids(raw_value: str | None) -> list[int]:
    if not raw_value:
        return list(DEFAULT_MENU_ITEM_IDS)
    ids: list[int] = []
    for raw in raw_value.split(","):
        value = raw.strip()
        if not value:
            continue
        try:
            ids.append(int(value))
        except ValueError as exc:
            raise InvalidMenuItemIdsError(value) from exc
    return ids or list(DEFAULT_MENU_ITEM_IDS)


def _build_experiment_configs() -> list[ExperimentConfig]:
    configs: list[ExperimentConfig] = []
    for name, temperature, top_p in BASE_EXPERIMENTS:
        for thinking_level in DEFAULT_THINKING_LEVELS:
            for model in DEFAULT_MODELS:
                # Gemini 3 Pro Preview currently does not support 'medium'
                # thinking level.
                if (
                    thinking_level == "medium"
                    and model == GeminiModel.GEMINI_3_PRO_PREVIEW.value
                ):
                    continue

                model_label = model.replace("-", "_")
                configs.append(
                    ExperimentConfig(
                        name=f"{name}_{thinking_level}_{model_label}",
                        temperature=temperature,
                        top_p=top_p,
                        thinking_level=thinking_level,
                        model=model,
                    )
                )
    return configs


def _slugify(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in value)


def _run_agent_sync(
    *,
    config: ExperimentConfig,
    item: MenuItemInfo,
    include_raw: bool,
) -> dict[str, object]:
    agent = MacroResolverAgent(
        config=MacroResolverConfig(
            model=config.model,
            temperature=config.temperature,
            top_p=config.top_p,
            thinking_level=config.thinking_level,
        )
    )
    macros = asyncio.run(
        agent.resolve(
            MacroResolverInput(
                item_name=item.name,
                item_description=item.description,
                venue_name=item.venue_name,
                venue_address=item.venue_address,
            )
        )
    )
    payload: dict[str, object] = {
        "macros": macros.model_dump(mode="json"),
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
    item: MenuItemInfo | None,
    config: ExperimentConfig,
    include_raw: bool,
    semaphore: asyncio.Semaphore,
) -> dict[str, object]:
    if item is None:
        return {
            "config_name": config.name,
            "menu_item_id": None,
            "status": "skipped",
            "reason": "menu_item_not_found",
        }

    async with semaphore:
        started_at = datetime.now(UTC)
        timer_start = time.perf_counter()
        try:
            payload = await asyncio.to_thread(
                _run_agent_sync,
                config=config,
                item=item,
                include_raw=include_raw,
            )
            macros_payload_raw = payload.get("macros")
            macros_payload: dict[str, object] = {}
            if isinstance(macros_payload_raw, dict):
                macros_payload = cast(dict[str, object], macros_payload_raw)
            warnings_raw = macros_payload.get("warnings")
            warnings = warnings_raw if isinstance(warnings_raw, list) else None
            errors_raw = macros_payload.get("errors")
            errors = errors_raw if isinstance(errors_raw, list) else None
            confidence_raw = macros_payload.get("confidence")
            confidence = (
                float(confidence_raw)
                if isinstance(confidence_raw, (int, float))
                else None
            )
            result: dict[str, object] = {
                "config_name": config.name,
                "menu_item_id": item.id,
                "item_name": item.name,
                "venue_name": item.venue_name,
                "venue_address": item.venue_address,
                "status": "ok",
                "started_at": started_at.isoformat(),
                "duration_ms": int((time.perf_counter() - timer_start) * 1000),
                "llm_latency_ms": payload.get("llm_latency_ms"),
                "initial_input": payload.get("initial_input"),
                "macros": macros_payload,
                "confidence": confidence,
                "warnings": warnings,
                "errors": errors,
                "raw_response": payload.get("raw_response"),
            }
        except Exception as exc:  # noqa: BLE001
            logger.exception(
                "Macro resolution failed for menu item {} (config={})",
                item.id,
                config.name,
            )
            return {
                "config_name": config.name,
                "menu_item_id": item.id,
                "item_name": item.name,
                "venue_name": item.venue_name,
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

    confidences = [
        r.get("confidence") for r in successes if r.get("confidence") is not None
    ]
    warnings_count = sum(1 for r in successes if r.get("warnings"))
    errors_count = sum(1 for r in successes if r.get("errors"))
    durations = [r.get("duration_ms", 0) for r in successes]
    avg_duration_ms = sum(durations) / len(durations) if durations else 0.0

    calories = []
    protein_g = []
    carbs_g = []
    fat_g = []
    for result in successes:
        macros_raw_obj = result.get("macros")
        if not isinstance(macros_raw_obj, dict):
            continue
        macros_raw = cast(dict[str, Any], macros_raw_obj)
        if isinstance(macros_raw.get("calories"), (int, float)):
            calories.append(float(macros_raw["calories"]))
        if isinstance(macros_raw.get("protein_g"), (int, float)):
            protein_g.append(float(macros_raw["protein_g"]))
        if isinstance(macros_raw.get("carbs_g"), (int, float)):
            carbs_g.append(float(macros_raw["carbs_g"]))
        if isinstance(macros_raw.get("fat_g"), (int, float)):
            fat_g.append(float(macros_raw["fat_g"]))

    avg_confidence = sum(confidences) / len(confidences) if confidences else None

    def _avg(values: list[float]) -> float | None:
        if not values:
            return None
        return sum(values) / len(values)

    return {
        "total": total,
        "successes": len(successes),
        "skipped": len(skipped),
        "errors": len(errors),
        "avg_duration_ms": avg_duration_ms,
        "avg_confidence": avg_confidence,
        "avg_calories": _avg(calories),
        "avg_protein_g": _avg(protein_g),
        "avg_carbs_g": _avg(carbs_g),
        "avg_fat_g": _avg(fat_g),
        "warnings_count": warnings_count,
        "errors_count": errors_count,
        "error_types": error_types,
        "error_samples": [err.get("error") for err in errors[:5]],
    }


def _json_serializable(obj: object) -> object:
    """Helper to serialize datetimes and other types in JSON."""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    return str(obj)


def _default_output_dir() -> Path:
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%SZ")
    return (
        Path(__file__).resolve().parent
        / "outputs"
        / "macro_resolver_experiments"
        / timestamp
    )


def _save_individual_result(
    output_dir: Path,
    result: dict[str, object],
) -> None:
    """Save an individual experiment result to disk immediately."""
    results_dir = output_dir / "individual_results"
    results_dir.mkdir(parents=True, exist_ok=True)

    config_name = str(result.get("config_name", "unknown"))
    item_id = str(result.get("menu_item_id", "unknown"))
    timestamp = datetime.now(UTC).strftime("%H%M%S_%f")
    filename = f"{_slugify(config_name)}_item_{item_id}_{timestamp}.json"

    (results_dir / filename).write_text(
        json.dumps(result, indent=2, default=_json_serializable),
        encoding="utf-8",
    )


def _write_outputs(
    *,
    output_dir: Path,
    configs: list[ExperimentConfig],
    menu_item_ids: list[int],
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
            json.dumps(payload, indent=2, default=_json_serializable),
            encoding="utf-8",
        )

    summary = {
        "generated_at": datetime.now(UTC).isoformat(),
        "menu_item_ids": menu_item_ids,
        "configs": list(config_index.values()),
        "results": {
            name: _summarize_results(items) for name, items in results_by_config.items()
        },
        "files": {name: f"{_slugify(name)}.json" for name in results_by_config},
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, default=_json_serializable),
        encoding="utf-8",
    )


async def _dispatch_all(
    *,
    menu_item_ids: list[int],
    configs: list[ExperimentConfig],
    concurrency: int,
    include_raw: bool,
    output_dir: Path,
) -> None:
    logger.info(
        "Starting macro resolver experiments: items={} configs={} concurrency={}",
        len(menu_item_ids),
        len(configs),
        concurrency,
    )

    items: dict[int, MenuItemInfo | None] = {}
    async with get_session(None) as session:
        stmt = (
            select(MenuItemModel, VenueModel)
            .join(VenueModel, VenueModel.id == MenuItemModel.venue_id)
            .where(MenuItemModel.id.in_(menu_item_ids))
        )
        result = await session.execute(stmt)
        found_ids = set()
        for menu_item, venue in result.all():
            found_ids.add(menu_item.id)
            items[menu_item.id] = MenuItemInfo(
                id=menu_item.id,
                name=menu_item.name,
                description=menu_item.description or "",
                venue_name=venue.name,
                venue_address=venue.full_address,
            )

        missing_ids = [item_id for item_id in menu_item_ids if item_id not in found_ids]
        for missing_id in missing_ids:
            logger.warning("Menu item {} not found; skipping", missing_id)
            items[missing_id] = None

    semaphore = asyncio.Semaphore(concurrency)
    total_tasks = len(items) * len(configs)
    progress: dict[str, int] = {"done": 0}
    progress_lock = asyncio.Lock()

    async def _run_with_progress(
        *,
        task_index: int,
        item: MenuItemInfo | None,
        config: ExperimentConfig,
    ) -> dict[str, object]:
        menu_item_id = item.id if item else None
        logger.info(
            "Starting run {}/{} config={} menu_item={}",
            task_index + 1,
            total_tasks,
            config.name,
            menu_item_id,
        )
        result = await _run_experiment(
            item=item,
            config=config,
            include_raw=include_raw,
            semaphore=semaphore,
        )

        # Save individual result immediately to avoid data loss on later errors
        await asyncio.to_thread(
            _save_individual_result,
            output_dir=output_dir,
            result=result,
        )

        async with progress_lock:
            progress["done"] += 1
            done = progress["done"]
        logger.info(
            "Finished run {}/{} config={} menu_item={} status={}",
            done,
            total_tasks,
            result.get("config_name"),
            result.get("menu_item_id"),
            result.get("status"),
        )
        return result

    tasks: list[asyncio.Task[dict[str, object]]] = []
    task_index = 0
    for item_id in menu_item_ids:
        item = items.get(item_id)
        for config in configs:
            tasks.append(
                asyncio.create_task(
                    _run_with_progress(
                        task_index=task_index,
                        item=item,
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
        menu_item_ids=menu_item_ids,
        results_by_config=results_by_config,
    )

    logger.info("Experiment results written to {}", output_dir)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run macro resolver experiments for menu items with macro estimation."
        )
    )
    parser.add_argument(
        "--menu-item-ids",
        type=str,
        default=None,
        help="Comma-separated list of menu item IDs. Defaults to the preset list.",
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
        menu_item_ids = _parse_menu_item_ids(args.menu_item_ids)
        configs = _build_experiment_configs()
        output_dir = (
            Path(args.output_dir).expanduser().resolve()
            if args.output_dir
            else _default_output_dir()
        )
        asyncio.run(
            _dispatch_all(
                menu_item_ids=menu_item_ids,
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
