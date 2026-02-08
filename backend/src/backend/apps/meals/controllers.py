from litestar import Controller, post
from litestar.exceptions import HTTPException
from litestar.status_codes import HTTP_200_OK, HTTP_404_NOT_FOUND
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.meals.errors import (
    MealRecommendationGenerationError,
    MealRecommendationNotFoundError,
)
from backend.apps.meals.recommendation.schemas import (
    MealRecommendationRequest,
    MealRecommendationResponse,
)
from backend.apps.meals.recommendation.service import recommend_meal


class MealsController(Controller):
    path = "/api/meals"

    @post(path="/recommendation", status_code=HTTP_200_OK)
    async def recommend(
        self,
        db_session: AsyncSession,
        data: MealRecommendationRequest,
    ) -> MealRecommendationResponse:
        try:
            return await recommend_meal(session=db_session, request=data)
        except MealRecommendationNotFoundError as exc:
            raise HTTPException(
                status_code=HTTP_404_NOT_FOUND,
                detail=exc.detail,
            ) from None
        except MealRecommendationGenerationError as exc:
            raise HTTPException(
                status_code=HTTP_404_NOT_FOUND,
                detail=exc.detail,
            ) from None
