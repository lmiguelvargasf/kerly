import json
from dataclasses import dataclass

import mistune
from markupsafe import Markup
from starlette.requests import Request
from starlette_admin._types import RequestAction
from starlette_admin.fields import JSONField, TextAreaField, URLField

_markdown_renderer = mistune.create_markdown(escape=True)
_TOASTUI_CSS_URL = "https://uicdn.toast.com/editor/latest/toastui-editor.min.css"
_TOASTUI_JS_URL = "https://uicdn.toast.com/editor/latest/toastui-editor-all.min.js"
_PRISM_CSS_URL = "https://cdn.jsdelivr.net/npm/prismjs@1.29.0/themes/prism.min.css"
_PRISM_JS_URL = "https://cdn.jsdelivr.net/npm/prismjs@1.29.0/prism.min.js"
_PRISM_JSON_JS_URL = (
    "https://cdn.jsdelivr.net/npm/prismjs@1.29.0/components/prism-json.min.js"
)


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


@dataclass
class PrettyJSONField(JSONField):
    display_template: str = "displays/pretty_json.html"

    def __post_init__(self) -> None:
        super().__post_init__()
        self.display_template = "displays/pretty_json.html"

    def additional_css_links(
        self, request: Request, action: RequestAction
    ) -> list[str]:
        if action != RequestAction.DETAIL:
            return []
        return [_PRISM_CSS_URL]

    def additional_js_links(self, request: Request, action: RequestAction) -> list[str]:
        if action != RequestAction.DETAIL:
            return []
        return [_PRISM_JS_URL, _PRISM_JSON_JS_URL]

    async def serialize_value(
        self, request: Request, value: object, action: RequestAction
    ) -> object:
        if action != RequestAction.DETAIL or value in (None, ""):
            return await super().serialize_value(request, value, action)
        pretty_json = json.dumps(value, indent=2)
        escaped_json = Markup.escape(pretty_json)
        return (
            Markup(
                '<div class="field-json" style="max-height: 420px; overflow: auto;">'
                '<pre><code class="language-json">'
            )
            + escaped_json
            + Markup("</code></pre></div>")
        )
