from dataclasses import dataclass

import mistune
from starlette.requests import Request
from starlette_admin._types import RequestAction
from starlette_admin.fields import TextAreaField, URLField

_markdown_renderer = mistune.create_markdown(escape=True)
_TOASTUI_CSS_URL = "https://uicdn.toast.com/editor/latest/toastui-editor.min.css"
_TOASTUI_JS_URL = "https://uicdn.toast.com/editor/latest/toastui-editor-all.min.js"


@dataclass
class AdminLinkField(URLField):
    link_label: str = "Open Link"
    render_function_key: str = "admin_link"
    display_template: str = "displays/admin_link.html"

    def additional_js_links(self, request: Request, action: RequestAction) -> list[str]:
        if action != RequestAction.LIST:
            return []
        return [
            str(
                request.url_for(
                    f"{request.app.state.ROUTE_NAME}:statics",
                    path="js/admin_link.js",
                )
            )
        ]


@dataclass
class MarkdownField(TextAreaField):
    display_template: str = "displays/markdown.html"
    form_template: str = "forms/markdown_editor.html"

    def _render_editor(self, action: RequestAction) -> bool:
        return action in (RequestAction.CREATE, RequestAction.EDIT)

    def additional_css_links(
        self, request: Request, action: RequestAction
    ) -> list[str]:
        if not self._render_editor(action):
            return []
        return [_TOASTUI_CSS_URL]

    def additional_js_links(self, request: Request, action: RequestAction) -> list[str]:
        if not self._render_editor(action):
            return []
        return [_TOASTUI_JS_URL]

    async def serialize_value(
        self, request: Request, value: object, action: RequestAction
    ) -> object:
        if action == RequestAction.DETAIL and value not in (None, ""):
            return _markdown_renderer(str(value))
        return value
