from typing import Literal, TypedDict


class GoogleSearchTool(TypedDict):
    type: Literal["google_search"]


class UrlContextTool(TypedDict):
    type: Literal["url_context"]
