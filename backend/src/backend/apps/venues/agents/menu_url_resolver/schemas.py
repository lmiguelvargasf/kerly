from pydantic import BaseModel, Field


class MenuUrlResolution(BaseModel):
    menu_url: str | None = Field(
        default=None, description="The URL of the menu if found, otherwise null."
    )
    thought_process: str = Field(
        description="Brief explanation of why this domain is valid"
    )
