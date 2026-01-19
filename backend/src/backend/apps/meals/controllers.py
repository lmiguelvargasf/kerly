from dataclasses import dataclass
from typing import Literal

from litestar import Controller, post
from litestar.exceptions import HTTPException
from litestar.status_codes import HTTP_200_OK


@dataclass
class UserHealthData:
    weight: float
    weight_unit: Literal["lbs", "kg"]
    height: float
    height_unit: Literal["ft", "cm"]
    activity_level: Literal["sedentary", "light", "moderate", "high"]
    latitude: float
    longitude: float


@dataclass
class MealsResponse:
    message: str


class MealsController(Controller):
    path = "/api/meals"

    @post(path="", status_code=HTTP_200_OK)
    async def submit_health_data(self, data: UserHealthData) -> dict[str, str]:
        if not -90 <= data.latitude <= 90 or not -180 <= data.longitude <= 180:
            raise HTTPException(status_code=400, detail="Location is not valid.")
        # Here we would typically save to the database.
        # For now, we just acknowledge receipt as requested.
        return {
            "message": (
                f"Successfully received data: {data.weight}{data.weight_unit}, "
                f"{data.height}{data.height_unit}, {data.activity_level} activity."
            )
        }
