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
    DIVERSITY_AGENT_POOL_INPUT_SIZE,
    DIVERSITY_MIN_POOL_SIZE,
    DIVERSITY_ORDER_BONUS,
    DIVERSITY_POOL_SIZE,
    DIVERSITY_SAMPLING_TEMPERATURE,
    DIVERSITY_SCORE_BAND,
    DIVERSITY_SCORE_JITTER,
    FINAL_SELECTION_SCORE_BAND,
    FINAL_SELECTION_TEMPERATURE,
    MAX_ALTERNATIVES,
    MIN_REQUIRED_CANDIDATES,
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


@dataclass(slots=True)
class AgentCandidateSelection:
    ordered_candidates: list[Candidate]
    adjusted_scores: dict[int, float]
    diversified_ids: set[int]


class _AgentConfigProtocol(Protocol):
    model: str


class RecommendationAgentProtocol(Protocol):
    config: _AgentConfigProtocol

    async def resolve(
        self,
        input_data: MealRecommendationInput,
    ) -> MealRecommendationOutput: ...


class _RandomLike(Protocol):
    def uniform(self, a: float, b: float) -> float: ...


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


def _to_agent_candidate(
    candidate: Candidate,
    *,
    score_override: float | None = None,
) -> MealRecommendationCandidate:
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
        score=score_override if score_override is not None else candidate.score,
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


def _weighted_sample_without_replacement(
    *,
    items: list[Candidate],
    weights: list[float],
    rng: _RandomLike,
) -> list[Candidate]:
    sampled: list[Candidate] = []
    remaining_items = list(items)
    remaining_weights = [max(weight, 0.0) for weight in weights]

    while remaining_items:
        total_weight = sum(remaining_weights)
        if total_weight <= 0:
            sampled.extend(remaining_items)
            break

        threshold = rng.uniform(0.0, total_weight)
        cumulative = 0.0
        selected_index = len(remaining_items) - 1
        for index, weight in enumerate(remaining_weights):
            cumulative += weight
            if threshold <= cumulative:
                selected_index = index
                break

        sampled.append(remaining_items.pop(selected_index))
        remaining_weights.pop(selected_index)

    return sampled


def _build_agent_candidate_selection(
    *,
    ranked_candidates: list[Candidate],
    limit_candidates: int,
    rng: _RandomLike,
) -> AgentCandidateSelection:
    limited_candidates = ranked_candidates[:limit_candidates]
    if not limited_candidates:
        return AgentCandidateSelection(
            ordered_candidates=[],
            adjusted_scores={},
            diversified_ids=set(),
        )

    top_score = limited_candidates[0].score
    exploration_pool: list[Candidate] = []
    for candidate in limited_candidates[:DIVERSITY_POOL_SIZE]:
        score_gap = top_score - candidate.score
        if (
            len(exploration_pool) < DIVERSITY_MIN_POOL_SIZE
            or score_gap <= DIVERSITY_SCORE_BAND
        ):
            exploration_pool.append(candidate)
            continue
        break

    if len(exploration_pool) < 2:
        return AgentCandidateSelection(
            ordered_candidates=limited_candidates,
            adjusted_scores={
                candidate.menu_item.id: round(candidate.score, 4)
                for candidate in limited_candidates
            },
            diversified_ids=set(),
        )

    temp = max(DIVERSITY_SAMPLING_TEMPERATURE, 0.01)
    pool_weights = [
        math.exp((candidate.score - top_score) / temp) for candidate in exploration_pool
    ]
    diversified_pool = _weighted_sample_without_replacement(
        items=exploration_pool,
        weights=pool_weights,
        rng=rng,
    )

    selected_pool = diversified_pool
    if len(diversified_pool) > DIVERSITY_AGENT_POOL_INPUT_SIZE:
        selected_pool = diversified_pool[:DIVERSITY_AGENT_POOL_INPUT_SIZE]

    selected_pool_ids = {candidate.menu_item.id for candidate in selected_pool}
    excluded_pool_ids = {
        candidate.menu_item.id
        for candidate in exploration_pool
        if candidate.menu_item.id not in selected_pool_ids
    }

    ordered_candidates = selected_pool + [
        candidate
        for candidate in limited_candidates
        if (
            candidate.menu_item.id not in selected_pool_ids
            and candidate.menu_item.id not in excluded_pool_ids
        )
    ]
    pool_rank_index = {
        candidate.menu_item.id: index for index, candidate in enumerate(selected_pool)
    }
    pool_size = max(len(selected_pool), 1)

    adjusted_scores: dict[int, float] = {}
    for candidate in ordered_candidates:
        adjusted_score = candidate.score
        if candidate.menu_item.id in selected_pool_ids:
            rank_index = pool_rank_index[candidate.menu_item.id]
            rank_weight = (pool_size - rank_index) / pool_size
            adjusted_score += DIVERSITY_ORDER_BONUS * rank_weight
            adjusted_score += rng.uniform(
                -DIVERSITY_SCORE_JITTER,
                DIVERSITY_SCORE_JITTER,
            )
        adjusted_scores[candidate.menu_item.id] = round(adjusted_score, 4)

    return AgentCandidateSelection(
        ordered_candidates=ordered_candidates,
        adjusted_scores=adjusted_scores,
        diversified_ids=selected_pool_ids,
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


def _sample_recommendation_from_agent_pool(
    *,
    recommended_id: int,
    alternative_ids: list[int],
    by_id: dict[int, Candidate],
    rng: _RandomLike,
) -> int:
    pool_ids = [recommended_id] + [
        candidate_id
        for candidate_id in alternative_ids
        if candidate_id in by_id and candidate_id != recommended_id
    ]
    pool_candidates = [by_id[candidate_id] for candidate_id in pool_ids]
    if len(pool_candidates) < 2:
        return recommended_id

    top_score = max(candidate.score for candidate in pool_candidates)
    eligible_candidates = [
        candidate
        for candidate in pool_candidates
        if top_score - candidate.score <= FINAL_SELECTION_SCORE_BAND
    ]
    if len(eligible_candidates) < 2:
        return recommended_id

    temp = max(FINAL_SELECTION_TEMPERATURE, 0.01)
    weights = [
        math.exp((candidate.score - top_score) / temp)
        for candidate in eligible_candidates
    ]
    sampled = _weighted_sample_without_replacement(
        items=eligible_candidates,
        weights=weights,
        rng=rng,
    )[0]
    return sampled.menu_item.id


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

        if expansion.expanded:
            warnings.append("radius_auto_expanded")
        if expansion.global_coverage_reached:
            warnings.append("global_coverage_reached")

        candidate_selection = _build_agent_candidate_selection(
            ranked_candidates=ranked_candidates,
            limit_candidates=request.limit_candidates,
            rng=random.SystemRandom(),
        )
        if candidate_selection.diversified_ids:
            warnings.append("candidate_diversified")

        agent_input = MealRecommendationInput(
            latitude=request.latitude,
            longitude=request.longitude,
            meal_type=meal_type,
            user_context=request.user_context,
            candidates=[
                _to_agent_candidate(
                    candidate,
                    score_override=candidate_selection.adjusted_scores[
                        candidate.menu_item.id
                    ],
                )
                for candidate in candidate_selection.ordered_candidates
            ],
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

        if request.user_context:
            sampled_recommendation_id = _sample_recommendation_from_agent_pool(
                recommended_id=recommended_candidate.menu_item.id,
                alternative_ids=selected_alternative_ids,
                by_id=by_id,
                rng=random.SystemRandom(),
            )
            if sampled_recommendation_id in by_id:
                if sampled_recommendation_id != recommended_candidate.menu_item.id:
                    warnings.append("recommendation_sampled_from_agent_pool")
                recommended_candidate = by_id[sampled_recommendation_id]

                candidate_pool_ids = [
                    generated.recommended_menu_item_id,
                    *selected_alternative_ids,
                ]
                remapped_alternative_ids: list[int] = []
                remapped_seen_ids: set[int] = set()
                for candidate_id in candidate_pool_ids:
                    if candidate_id == sampled_recommendation_id:
                        continue
                    if candidate_id in remapped_seen_ids:
                        continue
                    if candidate_id not in by_id:
                        continue
                    remapped_seen_ids.add(candidate_id)
                    remapped_alternative_ids.append(candidate_id)
                    if len(remapped_alternative_ids) == MAX_ALTERNATIVES:
                        break

                if len(remapped_alternative_ids) < MAX_ALTERNATIVES:
                    for candidate in ranked_candidates:
                        candidate_id = candidate.menu_item.id
                        if candidate_id == sampled_recommendation_id:
                            continue
                        if candidate_id in remapped_seen_ids:
                            continue
                        remapped_seen_ids.add(candidate_id)
                        remapped_alternative_ids.append(candidate_id)
                        if len(remapped_alternative_ids) == MAX_ALTERNATIVES:
                            break

                selected_alternative_ids = remapped_alternative_ids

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
