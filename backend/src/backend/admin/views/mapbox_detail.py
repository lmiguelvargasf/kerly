from __future__ import annotations

import inspect
from collections.abc import Awaitable, Sequence
from typing import Protocol, cast

from starlette.requests import Request
from starlette_admin._types import RequestAction

_MAPBOX_GL_CSS_URL = "https://api.mapbox.com/mapbox-gl-js/v3.18.1/mapbox-gl.css"
_MAPBOX_GL_JS_URL = "https://api.mapbox.com/mapbox-gl-js/v3.18.1/mapbox-gl.js"
_MAPBOX_GL_STYLE_URL = "mapbox://styles/mapbox/streets-v12"
_MAPBOX_MAP_JS_PATH = "js/mapbox_map.js"


class _MapboxDetailBase(Protocol):
    def _additional_css_links(
        self, request: Request, action: RequestAction
    ) -> Sequence[str]: ...

    def _additional_js_links(
        self, request: Request, action: RequestAction
    ) -> Sequence[str]: ...

    async def serialize(
        self,
        obj: object,
        request: Request,
        action: RequestAction,
        include_relationships: bool = True,
        include_select2: bool = False,
    ) -> dict[str, object]: ...


class MapboxDetailMixin:
    detail_template = "detail_with_map.html"
    map_title = "Map"
    map_zoom = 14.0
    map_style_url = _MAPBOX_GL_STYLE_URL

    def _additional_css_links(
        self, request: Request, action: RequestAction
    ) -> list[str]:
        base = cast(_MapboxDetailBase, super())
        links = list(base._additional_css_links(request, action))
        if action == RequestAction.DETAIL and _MAPBOX_GL_CSS_URL not in links:
            links.append(_MAPBOX_GL_CSS_URL)
        return links

    def _additional_js_links(
        self, request: Request, action: RequestAction
    ) -> list[str]:
        base = cast(_MapboxDetailBase, super())
        links = list(base._additional_js_links(request, action))
        if action != RequestAction.DETAIL:
            return links
        if _MAPBOX_GL_JS_URL not in links:
            links.append(_MAPBOX_GL_JS_URL)
        map_js_url = str(
            request.url_for(
                f"{request.app.state.ROUTE_NAME}:statics",
                path=_MAPBOX_MAP_JS_PATH,
            )
        )
        if map_js_url not in links:
            links.append(map_js_url)
        return links

    async def serialize(
        self,
        obj: object,
        request: Request,
        action: RequestAction,
        include_relationships: bool = True,
        include_select2: bool = False,
    ) -> dict[str, object]:
        base = cast(_MapboxDetailBase, super())
        obj_serialized = await base.serialize(
            obj,
            request,
            action,
            include_relationships=include_relationships,
            include_select2=include_select2,
        )
        if action != RequestAction.DETAIL:
            return obj_serialized
        map_view = self.get_map_view(obj, request)
        if inspect.isawaitable(map_view):
            map_view = await map_view
        if map_view:
            obj_serialized["map_view"] = map_view
            obj_serialized["map_title"] = self.map_title
        return obj_serialized

    def get_map_view(
        self, obj: object, request: Request
    ) -> dict[str, object] | None | Awaitable[dict[str, object] | None]:
        return None

    def build_map_view(
        self,
        *,
        latitude: float,
        longitude: float,
        zoom: float | None = None,
        style: str | None = None,
    ) -> dict[str, object]:
        from backend.apps.geo.mapbox import settings as mapbox_settings

        return {
            "token": mapbox_settings.mapboxgl_access_token,
            "latitude": float(latitude),
            "longitude": float(longitude),
            "zoom": float(self.map_zoom if zoom is None else zoom),
            "style": self.map_style_url if style is None else style,
        }
