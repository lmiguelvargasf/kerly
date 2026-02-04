import base64
from collections.abc import Mapping
from dataclasses import dataclass
from typing import cast

import mistune
from starlette.requests import Request
from starlette_admin._types import RequestAction
from starlette_admin.fields import EnumField, JSONField, TextAreaField, URLField

_markdown_renderer = mistune.create_markdown(escape=True)
_TOASTUI_CSS_URL = "https://uicdn.toast.com/editor/latest/toastui-editor.min.css"
_TOASTUI_JS_URL = "https://uicdn.toast.com/editor/latest/toastui-editor-all.min.js"
_JSONEDITOR_CSS_PATH = "css/jsoneditor.min.css"
_PRETTY_JSON_CSS_PATH = "css/pretty_json_viewer.css"
_JSONEDITOR_JS_PATH = "js/vendor/jsoneditor.min.js"
_PRETTY_JSON_JS_PATH = "js/pretty_json_viewer.js"
_BLOB_TOGGLE_CSS_PATH = "css/blob_toggle.css"
_BLOB_TOGGLE_JS_PATH = "js/blob_toggle.js"
_ADMIN_LABEL_LINK_JS_PATH = "js/admin_label_link.js"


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
class AdminLabelLinkField(URLField):
    link_label: str = "View"
    render_function_key: str = "admin_label_link"
    display_template: str = "displays/admin_label_link.html"

    async def serialize_value(
        self, request: Request, value: object, action: RequestAction
    ) -> object:
        if isinstance(value, dict):
            return value
        return await super().serialize_value(request, value, action)

    def additional_js_links(self, request: Request, action: RequestAction) -> list[str]:
        if action != RequestAction.LIST:
            return []
        return [
            str(
                request.url_for(
                    f"{request.app.state.ROUTE_NAME}:statics",
                    path=_ADMIN_LABEL_LINK_JS_PATH,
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
class ExpandableMarkdownField(MarkdownField):
    display_template: str = "displays/expandable_markdown.html"
    expandable_label: str | None = None

    def additional_css_links(
        self, request: Request, action: RequestAction
    ) -> list[str]:
        links = list(super().additional_css_links(request, action) or [])
        if action == RequestAction.DETAIL:
            links.append(
                str(
                    request.url_for(
                        f"{request.app.state.ROUTE_NAME}:statics",
                        path=_BLOB_TOGGLE_CSS_PATH,
                    )
                )
            )
        return links

    def additional_js_links(self, request: Request, action: RequestAction) -> list[str]:
        links = list(super().additional_js_links(request, action) or [])
        if action == RequestAction.DETAIL:
            links.append(
                str(
                    request.url_for(
                        f"{request.app.state.ROUTE_NAME}:statics",
                        path=_BLOB_TOGGLE_JS_PATH,
                    )
                )
            )
        return links


@dataclass
class PrettyJSONField(JSONField):
    display_template: str = "displays/pretty_json.html"

    def additional_css_links(
        self, request: Request, action: RequestAction
    ) -> list[str]:
        links = list(super().additional_css_links(request, action) or [])
        if action == RequestAction.DETAIL:
            links.append(
                str(
                    request.url_for(
                        f"{request.app.state.ROUTE_NAME}:statics",
                        path=_JSONEDITOR_CSS_PATH,
                    )
                )
            )
            links.append(
                str(
                    request.url_for(
                        f"{request.app.state.ROUTE_NAME}:statics",
                        path=_PRETTY_JSON_CSS_PATH,
                    )
                )
            )
        return links

    def additional_js_links(self, request: Request, action: RequestAction) -> list[str]:
        links = list(super().additional_js_links(request, action) or [])
        if action == RequestAction.DETAIL:
            links.append(
                str(
                    request.url_for(
                        f"{request.app.state.ROUTE_NAME}:statics",
                        path=_JSONEDITOR_JS_PATH,
                    )
                )
            )
            links.append(
                str(
                    request.url_for(
                        f"{request.app.state.ROUTE_NAME}:statics",
                        path=_PRETTY_JSON_JS_PATH,
                    )
                )
            )
        return links

    async def serialize_value(
        self, request: Request, value: object, action: RequestAction
    ) -> object:
        if action == RequestAction.DETAIL:
            return value
        return await super().serialize_value(request, value, action)


@dataclass
class ValueEnumField(EnumField):
    """EnumField that uses enum values for labels and values."""

    def __post_init__(self) -> None:
        if self.enum is not None:
            self.choices = [(member.value, member.value) for member in self.enum]
            self.enum = None
            self.coerce = str
        super().__post_init__()


@dataclass
class ExpandableBlobField(TextAreaField):
    display_template: str = "displays/expandable_blob.html"

    def additional_css_links(
        self, request: Request, action: RequestAction
    ) -> list[str]:
        links = list(super().additional_css_links(request, action) or [])
        if action == RequestAction.DETAIL:
            links.append(
                str(
                    request.url_for(
                        f"{request.app.state.ROUTE_NAME}:statics",
                        path=_BLOB_TOGGLE_CSS_PATH,
                    )
                )
            )
        return links

    def additional_js_links(self, request: Request, action: RequestAction) -> list[str]:
        links = list(super().additional_js_links(request, action) or [])
        if action == RequestAction.DETAIL:
            links.append(
                str(
                    request.url_for(
                        f"{request.app.state.ROUTE_NAME}:statics",
                        path=_BLOB_TOGGLE_JS_PATH,
                    )
                )
            )
        return links

    async def parse_obj(self, request: Request, obj: object) -> object:
        blob = getattr(obj, self.name, None)
        kind_hint = getattr(obj, "content_type_detected", None)
        if blob is None:
            return None
        return {"blob": blob, "kind_hint": kind_hint}

    async def serialize_value(
        self, request: Request, value: object, action: RequestAction
    ) -> object:
        blob, kind_hint = self._extract_blob(value)
        if blob is None:
            return None
        text_value = self._to_text(blob)
        if action != RequestAction.DETAIL:
            return await super().serialize_value(request, text_value, action)
        kind, mime = self._determine_blob_kind(blob, text_value, kind_hint)
        embed_url = None
        if kind in {"pdf", "image"}:
            encoded = base64.b64encode(blob).decode("ascii")
            embed_url = f"data:{mime};base64,{encoded}"
        return {
            "text": text_value,
            "kind": kind,
            "mime": mime,
            "length": len(blob),
            "embed_url": embed_url,
        }

    @staticmethod
    def _extract_blob(value: object) -> tuple[bytes | None, str | None]:
        if value is None:
            return None, None
        blob: object | None = None
        kind_hint: str | None = None
        if isinstance(value, Mapping):
            mapping_value = cast(Mapping[str, object], value)
            blob = mapping_value.get("blob")
            raw_hint = mapping_value.get("kind_hint")
            kind_hint = raw_hint if isinstance(raw_hint, str) else None
        else:
            blob = value
        if isinstance(blob, memoryview):
            blob = bytes(blob)
        if isinstance(blob, bytearray):
            blob = bytes(blob)
        if isinstance(blob, bytes):
            return blob, kind_hint
        if isinstance(blob, str):
            return blob.encode("utf-8"), kind_hint
        return None, kind_hint

    @classmethod
    def _determine_blob_kind(
        cls, blob: bytes, text: str, kind_hint: str | None
    ) -> tuple[str, str]:
        hint = (kind_hint or "").lower()
        if blob.startswith(b"%PDF-") or hint == "pdf":
            return "pdf", "application/pdf"
        image_mime = cls._detect_image_type(blob)
        if image_mime:
            return "image", image_mime
        if hint == "image":
            return "image", "application/octet-stream"
        if hint == "html" or cls._text_is_html(text):
            return "html", "text/html"
        return "text", "text/plain"

    @staticmethod
    def _detect_image_type(blob: bytes) -> str | None:
        if blob.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if blob.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if blob.startswith(b"RIFF") and len(blob) >= 12 and blob[8:12] == b"WEBP":
            return "image/webp"
        if blob.startswith((b"GIF87a", b"GIF89a")):
            return "image/gif"
        if blob.startswith(b"BM"):
            return "image/bmp"
        return None

    @staticmethod
    def _text_is_html(value: str) -> bool:
        trimmed = value.lstrip().lower()
        if not trimmed:
            return False
        if trimmed.startswith(("<!doctype html", "<html")):
            return True
        return "<html" in trimmed[:200] or "<body" in trimmed[:200]

    @staticmethod
    def _to_text(value: object) -> str:
        if isinstance(value, memoryview):
            value = bytes(value)
        if isinstance(value, (bytes, bytearray)):
            return value.decode("utf-8", errors="replace")
        return str(value)
