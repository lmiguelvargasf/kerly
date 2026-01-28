from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request
from starlette.responses import Response
from starlette.templating import Jinja2Templates
from starlette_admin.views import CustomView

from backend.apps.geo.models import SearchRegionModel

from .mapbox_detail import MapboxDetailMixin


class SearchRegionMapAdminView(MapboxDetailMixin, CustomView):
    label = "Coverage Map"
    name = "Coverage Map"
    identity = "search-region-map"
    icon = "fa fa-map"
    map_title = "Search Region Coverage"
    map_zoom = 10.5

    async def render(self, request: Request, templates: Jinja2Templates) -> Response:
        session: AsyncSession = request.state.session
        regions = list(
            await session.scalars(
                select(SearchRegionModel).order_by(SearchRegionModel.name)
            )
        )
        map_view = None
        if regions:
            avg_lat = sum(float(region.center_latitude) for region in regions) / len(
                regions
            )
            avg_lng = sum(float(region.center_longitude) for region in regions) / len(
                regions
            )
            map_view = self.build_map_view(latitude=avg_lat, longitude=avg_lng)
            map_view["polygons"] = [
                {
                    "type": "Feature",
                    "geometry": region.geojson_polygon,
                    "properties": {"name": region.name},
                }
                for region in regions
            ]
        return templates.TemplateResponse(
            request=request,
            name=self.template_path,
            context={
                "title": self.title(request),
                "map_view": map_view,
                "regions": regions,
            },
        )


view = SearchRegionMapAdminView(
    label="Coverage Map",
    icon="fa fa-map",
    path="/coverage-map",
    name="coverage-map",
    template_path="search_region_map.html",
)
