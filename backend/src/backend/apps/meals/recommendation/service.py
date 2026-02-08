import contextlib
import math
import random
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Never, Protocol, cast

from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.llmops.models import RunStatus
from backend.apps.llmops.services import create_run
from backend.apps.meals.agents.meal_recommender.schemas import (
    MealRecommendationCandidate,
    MealRecommendationInput,
    MealRecommendationOutput,
)
from backend.apps.meals.errors import (
    MealRecommendationGenerationError,
    MealRecommendationNotFoundError,
)

from .constants import (
    DEFAULT_MEAL_TYPE,
    DEFAULT_RADIUS_M,
    MAX_ALTERNATIVES,
    MIN_REQUIRED_CANDIDATES,
    VARIETY_POOL_SIZE,
    VARIETY_TEMPERATURE,
    MealType,
)
from .geo import fibonacci_multipliers, has_global_coverage
from .queries import Candidate, list_candidates_within_radius
from .schemas import (
    MealRecommendationRequest,
    MealRecommendationResponse,
    RecommendationItem,
    RecommendationVenue,
)


@dataclass(slots=True)
class CandidateExpansionResult:
    candidates: list[Candidate]
    radius_used_m: int
    expanded: bool
    global_coverage_reached: bool


class _AgentConfigProtocol(Protocol):
    model: str


class RecommendationAgentProtocol(Protocol):
    config: _AgentConfigProtocol

    async def resolve(
        self,
        input_data: MealRecommendationInput,
    ) -> MealRecommendationOutput: ...


def _build_default_agent() -> RecommendationAgentProtocol:
    from backend.apps.meals.agents.meal_recommender.agent import (
        MealRecommendationAgent,
    )

    return cast(RecommendationAgentProtocol, MealRecommendationAgent())


def _raise_no_recommendation_candidates() -> Never:
    raise MealRecommendationNotFoundError("no_recommendation_candidates")


def _raise_recommendation_generation_failed() -> Never:
    raise MealRecommendationGenerationError("recommendation_generation_failed")


def _to_price_string(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return f"{value:.2f}"


def _to_meal_type(meal_type: str | None) -> MealType:
    if meal_type == "dinner":
        return "dinner"
    return DEFAULT_MEAL_TYPE


_NON_MEAL_KEYWORDS = (
    "cocktail",
    "martini",
    "mocktail",
    "spritz",
    "margarita",
    "negroni",
    "old fashioned",
    "manhattan",
    "daiquiri",
    "mojito",
    "sangria",
    "beer",
    "lager",
    "ale",
    "stout",
    "porter",
    "wine",
    "champagne",
    "prosecco",
    "cava",
    "cider",
    "soda",
    "juice",
    "smoothie",
    "latte",
    "espresso",
    "coffee",
    "tea",
    "kombucha",
    "beverage",
    "drink",
)


def _filter_meal_candidates(ranked_candidates: list[Candidate]) -> list[Candidate]:
    filtered: list[Candidate] = []
    for candidate in ranked_candidates:
        name = (candidate.menu_item.name or "").lower()
        description = (candidate.menu_item.description or "").lower()
        text = f"{name} {description}".strip()
        if not text:
            filtered.append(candidate)
            continue
        if any(keyword in text for keyword in _NON_MEAL_KEYWORDS):
            continue
        filtered.append(candidate)
    return filtered


def _select_preferred_recommendation_id(
    ranked_candidates: list[Candidate],
) -> int | None:
    if len(ranked_candidates) < 2:
        return None

    pool_size = min(len(ranked_candidates), VARIETY_POOL_SIZE)
    pool = ranked_candidates[:pool_size]

    scores = [candidate.score for candidate in pool]
    max_score = max(scores)
    temperature = max(VARIETY_TEMPERATURE, 0.1)
    weights = [math.exp((score - max_score) / temperature) for score in scores]

    rng = random.SystemRandom()
    return rng.choices(pool, weights=weights, k=1)[0].menu_item.id


def _to_agent_candidate(candidate: Candidate) -> MealRecommendationCandidate:
    menu_item = candidate.menu_item
    venue = candidate.venue
    venue_parts = [
        venue.address1,
        venue.address2,
        venue.address3,
        venue.city,
        venue.state,
        venue.zip_code,
        venue.country,
    ]
    venue_address = ", ".join(part for part in venue_parts if part) or None

    if (
        menu_item.calories is None
        or menu_item.protein_g is None
        or menu_item.carbs_g is None
        or menu_item.fat_g is None
    ):
        raise MealRecommendationNotFoundError("invalid_macro_candidate")

    return MealRecommendationCandidate(
        menu_item_id=menu_item.id,
        name=menu_item.name,
        description=menu_item.description,
        price=float(menu_item.price) if menu_item.price is not None else None,
        calories=menu_item.calories,
        protein_g=float(menu_item.protein_g),
        carbs_g=float(menu_item.carbs_g),
        fat_g=float(menu_item.fat_g),
        distance_m=candidate.distance_m,
        score=candidate.score,
        venue_name=venue.name,
        venue_address=venue_address,
    )


def _to_response_item(candidate: Candidate) -> RecommendationItem:
    menu_item = candidate.menu_item
    venue = candidate.venue

    if (
        venue.latitude is None
        or venue.longitude is None
        or menu_item.calories is None
        or menu_item.protein_g is None
        or menu_item.carbs_g is None
        or menu_item.fat_g is None
    ):
        raise MealRecommendationNotFoundError("invalid_response_candidate")

    return RecommendationItem(
        menu_item_id=menu_item.id,
        name=menu_item.name,
        description=menu_item.description,
        price=_to_price_string(menu_item.price),
        calories=menu_item.calories,
        protein_g=float(menu_item.protein_g),
        carbs_g=float(menu_item.carbs_g),
        fat_g=float(menu_item.fat_g),
        distance_m=round(candidate.distance_m, 2),
        score=round(candidate.score, 4),
        venue=RecommendationVenue(
            id=venue.id,
            name=venue.name,
            latitude=float(venue.latitude),
            longitude=float(venue.longitude),
            address1=venue.address1,
            address2=venue.address2,
            address3=venue.address3,
            city=venue.city,
            state=venue.state,
            zip_code=venue.zip_code,
            country=venue.country,
        ),
    )


async def _expand_candidates(
    *,
    session: AsyncSession,
    latitude: float,
    longitude: float,
    limit_candidates: int,
    meal_type: MealType,
) -> CandidateExpansionResult:
    selected: list[Candidate] = []
    radius_used_m = DEFAULT_RADIUS_M
    expanded = False
    global_coverage_reached = False

    for multiplier in fibonacci_multipliers():
        radius_used_m = DEFAULT_RADIUS_M * multiplier
        selected = await list_candidates_within_radius(
            session=session,
            latitude=latitude,
            longitude=longitude,
            radius_m=radius_used_m,
            limit_candidates=limit_candidates,
            meal_type=meal_type,
        )

        if multiplier > 1:
            expanded = True

        if len(selected) >= MIN_REQUIRED_CANDIDATES:
            break

        if has_global_coverage(latitude=latitude, radius_m=radius_used_m):
            global_coverage_reached = True
            break

    return CandidateExpansionResult(
        candidates=selected,
        radius_used_m=radius_used_m,
        expanded=expanded,
        global_coverage_reached=global_coverage_reached,
    )


def _build_output_json(
    *,
    recommended_id: int,
    alternative_ids: list[int],
    explanation: str,
    warnings: list[str] | None,
    ranked_candidates: list[Candidate],
) -> dict[str, object]:
    return {
        "recommended_menu_item_id": recommended_id,
        "alternative_menu_item_ids": alternative_ids,
        "explanation": explanation,
        "warnings": warnings,
        "score_snapshot": [
            {
                "menu_item_id": candidate.menu_item.id,
                "score": round(candidate.score, 4),
                "distance_m": round(candidate.distance_m, 2),
            }
            for candidate in ranked_candidates[:10]
        ],
    }


async def recommend_meal(
    *,
    session: AsyncSession,
    request: MealRecommendationRequest,
    agent: RecommendationAgentProtocol | None = None,
) -> MealRecommendationResponse:
    meal_type = _to_meal_type(request.meal_type)
    resolved_agent = agent or _build_default_agent()

    status = RunStatus.SUCCESS
    output_json: dict[str, object] | None = None
    error_message: str | None = None
    candidate_count = 0
    radius_used_m = DEFAULT_RADIUS_M
    warnings: list[str] = []

    started_at = time.perf_counter_ns()

    try:
        expansion = await _expand_candidates(
            session=session,
            latitude=request.latitude,
            longitude=request.longitude,
            limit_candidates=request.limit_candidates,
            meal_type=meal_type,
        )

        ranked_candidates = expansion.candidates
        radius_used_m = expansion.radius_used_m
        candidate_count = len(ranked_candidates)

        if candidate_count == 0:
            _raise_no_recommendation_candidates()

        filtered_candidates = _filter_meal_candidates(ranked_candidates)
        if len(filtered_candidates) >= MIN_REQUIRED_CANDIDATES:
            ranked_candidates = filtered_candidates
            candidate_count = len(ranked_candidates)
        else:
            warnings.append("non_meal_candidates_included")

        if expansion.expanded:
            warnings.append("radius_auto_expanded")
        if expansion.global_coverage_reached:
            warnings.append("global_coverage_reached")

        preferred_id = _select_preferred_recommendation_id(ranked_candidates)
        agent_input = MealRecommendationInput(
            latitude=request.latitude,
            longitude=request.longitude,
            meal_type=meal_type,
            candidates=[
                _to_agent_candidate(candidate)
                for candidate in ranked_candidates[: request.limit_candidates]
            ],
            preferred_recommended_menu_item_id=preferred_id,
            user_context=request.user_context,
        )

        generated = await resolved_agent.resolve(agent_input)

        by_id: dict[int, Candidate] = {}
        for candidate in ranked_candidates:
            by_id[int(candidate.menu_item.id)] = candidate

        recommended_candidate = by_id.get(int(generated.recommended_menu_item_id))
        if recommended_candidate is None:
            _raise_recommendation_generation_failed()
        recommended_candidate = cast(Candidate, recommended_candidate)

        selected_alternative_ids: list[int] = []
        seen_ids = {recommended_candidate.menu_item.id}

        for menu_item_id in generated.alternative_menu_item_ids:
            if menu_item_id in seen_ids:
                continue
            if menu_item_id not in by_id:
                continue
            seen_ids.add(menu_item_id)
            selected_alternative_ids.append(menu_item_id)
            if len(selected_alternative_ids) == MAX_ALTERNATIVES:
                break

        if len(selected_alternative_ids) < MAX_ALTERNATIVES:
            for candidate in ranked_candidates:
                menu_item_id = candidate.menu_item.id
                if menu_item_id in seen_ids:
                    continue
                seen_ids.add(menu_item_id)
                selected_alternative_ids.append(menu_item_id)
                if len(selected_alternative_ids) == MAX_ALTERNATIVES:
                    break

        if len(selected_alternative_ids) < MAX_ALTERNATIVES:
            warnings.append("alternatives_limited")

        warnings.extend(generated.warnings)
        warning_payload = warnings or None

        output_json = _build_output_json(
            recommended_id=recommended_candidate.menu_item.id,
            alternative_ids=selected_alternative_ids,
            explanation=generated.explanation,
            warnings=warning_payload,
            ranked_candidates=ranked_candidates,
        )

        return MealRecommendationResponse(
            recommended=_to_response_item(recommended_candidate),
            alternatives=[
                _to_response_item(by_id[menu_item_id])
                for menu_item_id in selected_alternative_ids
            ],
            explanation=generated.explanation,
            warnings=warning_payload,
        )
    except MealRecommendationNotFoundError as exc:
        status = RunStatus.ERROR
        error_message = f"{exc.__class__.__name__}:{exc.detail}"
        raise
    except MealRecommendationGenerationError as exc:
        status = RunStatus.ERROR
        error_message = f"{exc.__class__.__name__}:{exc}"
        raise
    except Exception as exc:
        status = RunStatus.ERROR
        error_message = f"{exc.__class__.__name__}:{exc}"
        raise
    finally:
        latency_ms = int((time.perf_counter_ns() - started_at) / 1_000_000)
        input_json = {
            "request": {
                "latitude": request.latitude,
                "longitude": request.longitude,
                "meal_type": request.meal_type,
                "limit_candidates": request.limit_candidates,
                "user_context": request.user_context,
            },
            "candidate_count": candidate_count,
            "radius_used_m": radius_used_m,
        }
        with contextlib.suppress(Exception):
            await create_run(
                session,
                job_type=None,
                job_id=None,
                feature="meal_recommendation",
                stage="meal-recommendation:agent",
                attempt=1,
                model=resolved_agent.config.model,
                input_json=input_json,
                output_json=output_json,
                latency_ms=latency_ms,
                status=status,
                error_message=error_message,
            )
            if session.in_transaction():
                await session.commit()
