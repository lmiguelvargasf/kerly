from pydantic import BaseModel, Field


def build_menu_url_prompt(name: str, address: str) -> str:
    return f"""You are an expert web researcher.
Goal: find the official menu URL for the restaurant described below.

Restaurant:
- Name: {name}
- Address: {address}

Process:
0) Remove any special characters from the name and address before searching.
1) Use Google Search (just one query)
    Search: <name> menu <address>
2) Locate the menu page or a direct menu PDF or image.
3) Prefer URLs on the restaurant's own domain. Avoid third-party delivery
   sites unless the official site only links there.
4) If you cannot find a reliable menu URL, return null.
5) Do not make up URLs, please only provide real URLs that you can verify.

Output:
Return ONLY a JSON object with the key "menu_url".
"""


class MenuURL(BaseModel):
    menu_url: str | None = Field(
        default=None, description="The URL of the menu if found, otherwise null."
    )
