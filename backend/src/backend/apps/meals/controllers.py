from typing import Annotated, Literal

from litestar import Controller, post
from litestar.status_codes import HTTP_200_OK
from msgspec import Meta, Struct


class UserHealthData(Struct):
    weight: float
    weight_unit: Literal["lbs", "kg"]
    height: float
    height_unit: Literal["ft", "cm"]
    activity_level: Literal["sedentary", "light", "moderate", "high"]
    latitude: Annotated[float, Meta(ge=-90, le=90)]
    longitude: Annotated[float, Meta(ge=-180, le=180)]


class MealsResponse(Struct):
    message: str


class MealsController(Controller):
    path = "/api/meals"

    @post(path="", status_code=HTTP_200_OK)
    async def submit_health_data(self, data: UserHealthData) -> MealsResponse:
        # Here we would typically save to the database.
        # For now, we just acknowledge receipt as requested.
        return MealsResponse(
            message=(
                f"Successfully received data: {data.weight}{data.weight_unit}, "
                f"{data.height}{data.height_unit}, {data.activity_level} activity."
            )
        )
