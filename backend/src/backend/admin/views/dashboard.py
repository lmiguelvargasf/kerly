import datetime
from collections.abc import Mapping, Sequence
from typing import Any, Final

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request
from starlette.responses import Response
from starlette.templating import Jinja2Templates
from starlette_admin.views import CustomView

from backend.apps.geo.models import SearchRegionModel
from backend.apps.llmops.models import RunModel
from backend.apps.meals.models import MacroSyncJobModel
from backend.apps.users.models import UserModel
from backend.apps.venues.models import MenuItemModel, MenuSyncJobModel, VenueModel

_MENU_ITEM_STATUS_ORDER: Final[tuple[str, ...]] = (
    "pending",
    "computed",
    "validated",
    "failed",
)
_MENU_ITEM_STATUS_LABELS: Final[dict[str, str]] = {
    "pending": "Pending",
    "computed": "Computed",
    "validated": "Validated",
    "failed": "Failed",
}
_MENU_ITEM_STATUS_TONES: Final[dict[str, str]] = {
    "pending": "warning",
    "computed": "info",
    "validated": "success",
    "failed": "danger",
}

_MENU_SYNC_STATUS_ORDER: Final[tuple[str, ...]] = (
    "pending",
    "url_resolved",
    "no_url_found",
    "extracted",
    "synced",
    "failed",
)
_MENU_SYNC_STATUS_LABELS: Final[dict[str, str]] = {
    "pending": "Pending",
    "url_resolved": "URL Resolved",
    "no_url_found": "No URL Found",
    "extracted": "Extracted",
    "synced": "Synced",
    "failed": "Failed",
}
_MENU_SYNC_STATUS_TONES: Final[dict[str, str]] = {
    "pending": "warning",
    "url_resolved": "info",
    "no_url_found": "danger",
    "extracted": "info",
    "synced": "success",
    "failed": "danger",
}

_MACRO_SYNC_STATUS_ORDER: Final[tuple[str, ...]] = (
    "pending",
    "resolved",
    "synced",
    "failed",
)
_MACRO_SYNC_STATUS_LABELS: Final[dict[str, str]] = {
    "pending": "Pending",
    "resolved": "Resolved",
    "synced": "Synced",
    "failed": "Failed",
}
_MACRO_SYNC_STATUS_TONES: Final[dict[str, str]] = {
    "pending": "warning",
    "resolved": "info",
    "synced": "success",
    "failed": "danger",
}

_RUN_STATUS_ORDER: Final[tuple[str, ...]] = ("pending", "success", "error")
_RUN_STATUS_LABELS: Final[dict[str, str]] = {
    "pending": "Pending",
    "success": "Success",
    "error": "Error",
}
_RUN_STATUS_TONES: Final[dict[str, str]] = {
    "pending": "warning",
    "success": "success",
    "error": "danger",
}


def _enum_key(value: object | None) -> str:
    if value is None:
        return "unknown"
    enum_value = getattr(value, "value", None)
    if enum_value is None:
        return str(value)
    return str(enum_value)


def _percent(part: int, total: int) -> int:
    if total <= 0:
        return 0
    return round((part / total) * 100)


def _format_count(value: int) -> str:
    return f"{value:,}"


def _format_float(value: float | None, *, precision: int = 1) -> str:
    if value is None:
        return "N/A"
    return f"{value:.{precision}f}"


def _format_utc(value: datetime.datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=datetime.UTC)
    return value.astimezone(datetime.UTC).strftime("%Y-%m-%d %H:%M UTC")


def _health_tone(*, success_rate: int, failed: int, total: int) -> str:
    if total == 0:
        return "neutral"
    if failed == 0 and success_rate >= 80:
        return "success"
    if success_rate >= 60:
        return "warning"
    return "danger"


def _status_rows(
    *,
    counts: Mapping[str, int],
    total: int,
    order: Sequence[str],
    labels: Mapping[str, str],
    tones: Mapping[str, str],
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for key in order:
        count = int(counts.get(key, 0))
        rows.append(
            {
                "key": key,
                "label": labels.get(key, key.replace("_", " ").title()),
                "count": count,
                "share": _percent(count, total),
                "tone": tones.get(key, "muted"),
            }
        )
        seen.add(key)
    for key, raw_count in counts.items():
        if key in seen:
            continue
        count = int(raw_count)
        rows.append(
            {
                "key": key,
                "label": labels.get(key, key.replace("_", " ").title()),
                "count": count,
                "share": _percent(count, total),
                "tone": tones.get(key, "muted"),
            }
        )
    return rows


async def _count_created_since(
    *,
    session: AsyncSession,
    model: type[Any],
    since: datetime.datetime,
) -> int:
    value = await session.scalar(
        select(func.count(model.id)).where(model.created_at >= since)
    )
    return int(value or 0)


async def _latest_created_at(
    *,
    session: AsyncSession,
    model: type[Any],
) -> datetime.datetime | None:
    return await session.scalar(select(func.max(model.created_at)))


class DashboardAdminView(CustomView):
    async def render(self, request: Request, templates: Jinja2Templates) -> Response:
        session: AsyncSession = request.state.session
        now = datetime.datetime.now(datetime.UTC)
        twenty_four_hours_ago = now - datetime.timedelta(hours=24)
        seven_days_ago = now - datetime.timedelta(days=7)
        route_name: str = request.app.state.ROUTE_NAME

        def _list_url(identity: str) -> str:
            return str(request.url_for(f"{route_name}:list", identity=identity))

        def _custom_view_url(path: str) -> str:
            return str(request.url_for(route_name, path=path))

        user_summary = await session.execute(
            select(
                func.count(UserModel.id),
                func.coalesce(
                    func.sum(case((UserModel.is_active.is_(True), 1), else_=0)),
                    0,
                ),
                func.coalesce(
                    func.sum(case((UserModel.is_admin.is_(True), 1), else_=0)),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (UserModel.last_login_at >= seven_days_ago, 1),
                            else_=0,
                        )
                    ),
                    0,
                ),
            ).where(UserModel.deleted_at.is_(None))
        )
        (
            users_total_raw,
            users_active_raw,
            users_admin_raw,
            users_logged_in_week_raw,
        ) = user_summary.one()

        venue_summary = await session.execute(
            select(
                func.count(VenueModel.id),
                func.coalesce(
                    func.sum(
                        case(
                            (VenueModel.menu_items_ready_for_macro_sync.is_(True), 1),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(case((VenueModel.menu_url.is_not(None), 1), else_=0)),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case((VenueModel.resolved_menu_url.is_not(None), 1), else_=0)
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    VenueModel.menu_url.is_not(None),
                                    VenueModel.resolved_menu_url.is_(None),
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.avg(VenueModel.rating),
            ).where(VenueModel.deleted_at.is_(None))
        )
        (
            venues_total_raw,
            venues_ready_raw,
            venues_menu_url_raw,
            venues_resolved_url_raw,
            venues_needing_resolution_raw,
            venues_avg_rating_raw,
        ) = venue_summary.one()

        users_total = int(users_total_raw or 0)
        users_active = int(users_active_raw or 0)
        users_admin = int(users_admin_raw or 0)
        users_logged_in_week = int(users_logged_in_week_raw or 0)

        venues_total = int(venues_total_raw or 0)
        venues_ready = int(venues_ready_raw or 0)
        venues_menu_url = int(venues_menu_url_raw or 0)
        venues_resolved_url = int(venues_resolved_url_raw or 0)
        venues_needing_resolution = int(venues_needing_resolution_raw or 0)
        venues_avg_rating = (
            float(venues_avg_rating_raw) if venues_avg_rating_raw is not None else None
        )

        menu_items_total = int(
            (await session.scalar(select(func.count(MenuItemModel.id)))) or 0
        )
        search_regions_total = int(
            (await session.scalar(select(func.count(SearchRegionModel.id)))) or 0
        )

        menu_item_status_result = await session.execute(
            select(
                MenuItemModel.macro_status,
                func.count(MenuItemModel.id),
            ).group_by(MenuItemModel.macro_status)
        )
        menu_item_status_counts = {
            _enum_key(status): int(count)
            for status, count in menu_item_status_result.all()
        }

        menu_sync_status_result = await session.execute(
            select(
                MenuSyncJobModel.status,
                func.count(MenuSyncJobModel.id),
            ).group_by(MenuSyncJobModel.status)
        )
        menu_sync_status_counts = {
            _enum_key(status): int(count)
            for status, count in menu_sync_status_result.all()
        }

        macro_sync_status_result = await session.execute(
            select(
                MacroSyncJobModel.status,
                func.count(MacroSyncJobModel.id),
            ).group_by(MacroSyncJobModel.status)
        )
        macro_sync_status_counts = {
            _enum_key(status): int(count)
            for status, count in macro_sync_status_result.all()
        }

        run_status_result = await session.execute(
            select(
                RunModel.status,
                func.count(RunModel.id),
            ).group_by(RunModel.status)
        )
        run_status_counts = {
            _enum_key(status): int(count) for status, count in run_status_result.all()
        }

        menu_item_ready_total = menu_item_status_counts.get(
            "computed", 0
        ) + menu_item_status_counts.get("validated", 0)
        macro_coverage_rate = _percent(menu_item_ready_total, menu_items_total)

        menu_sync_total = sum(menu_sync_status_counts.values())
        menu_sync_synced = menu_sync_status_counts.get("synced", 0)
        menu_sync_failed = menu_sync_status_counts.get("failed", 0)
        menu_sync_queue = (
            menu_sync_status_counts.get("pending", 0)
            + menu_sync_status_counts.get("url_resolved", 0)
            + menu_sync_status_counts.get("extracted", 0)
        )
        menu_sync_success_rate = _percent(menu_sync_synced, menu_sync_total)

        macro_sync_total = sum(macro_sync_status_counts.values())
        macro_sync_synced = macro_sync_status_counts.get("synced", 0)
        macro_sync_failed = macro_sync_status_counts.get("failed", 0)
        macro_sync_queue = macro_sync_status_counts.get(
            "pending", 0
        ) + macro_sync_status_counts.get("resolved", 0)
        macro_sync_success_rate = _percent(macro_sync_synced, macro_sync_total)

        runs_total = sum(run_status_counts.values())
        run_success = run_status_counts.get("success", 0)
        run_failed = run_status_counts.get("error", 0)
        run_queue = run_status_counts.get("pending", 0)
        run_success_rate = _percent(run_success, runs_total)

        average_latency_raw = await session.scalar(
            select(func.avg(RunModel.latency_ms)).where(
                RunModel.latency_ms.is_not(None)
            )
        )
        average_latency_ms = (
            round(float(average_latency_raw))
            if average_latency_raw is not None
            else None
        )

        venue_category_result = await session.execute(
            select(
                VenueModel.category,
                func.count(VenueModel.id),
            )
            .where(VenueModel.deleted_at.is_(None))
            .group_by(VenueModel.category)
            .order_by(func.count(VenueModel.id).desc(), VenueModel.category.asc())
            .limit(6)
        )
        venue_categories = [
            {
                "name": str(getattr(category, "value", category))
                .replace("_", " ")
                .title(),
                "count": int(count),
                "share": _percent(int(count), venues_total),
            }
            for category, count in venue_category_result.all()
        ]

        feature_result = await session.execute(
            select(
                RunModel.feature,
                func.count(RunModel.id),
            )
            .where(RunModel.feature.is_not(None))
            .group_by(RunModel.feature)
            .order_by(func.count(RunModel.id).desc(), RunModel.feature.asc())
            .limit(6)
        )
        top_features = [
            {
                "feature": str(feature),
                "count": int(count),
                "share": _percent(int(count), runs_total),
            }
            for feature, count in feature_result.all()
            if feature is not None
        ]

        recent_activity = [
            {
                "key": "users",
                "label": "New users in last 24h",
                "count": await _count_created_since(
                    session=session,
                    model=UserModel,
                    since=twenty_four_hours_ago,
                ),
                "url": _list_url("user"),
            },
            {
                "key": "venues",
                "label": "New venues in last 24h",
                "count": await _count_created_since(
                    session=session,
                    model=VenueModel,
                    since=twenty_four_hours_ago,
                ),
                "url": _list_url("venue"),
            },
            {
                "key": "menu-sync-jobs",
                "label": "Menu sync jobs in last 24h",
                "count": await _count_created_since(
                    session=session,
                    model=MenuSyncJobModel,
                    since=twenty_four_hours_ago,
                ),
                "url": _list_url("menu-sync-job"),
            },
            {
                "key": "macro-sync-jobs",
                "label": "Macro sync jobs in last 24h",
                "count": await _count_created_since(
                    session=session,
                    model=MacroSyncJobModel,
                    since=twenty_four_hours_ago,
                ),
                "url": _list_url("macro-sync-job"),
            },
            {
                "key": "runs",
                "label": "LLM runs in last 24h",
                "count": await _count_created_since(
                    session=session,
                    model=RunModel,
                    since=twenty_four_hours_ago,
                ),
                "url": _list_url("run"),
            },
        ]

        latest_login_at = await session.scalar(
            select(func.max(UserModel.last_login_at)).where(
                UserModel.deleted_at.is_(None)
            )
        )
        latest_events = [
            {
                "label": "Latest user login",
                "value": _format_utc(latest_login_at),
            },
            {
                "label": "Latest venue created",
                "value": _format_utc(
                    await _latest_created_at(session=session, model=VenueModel)
                ),
            },
            {
                "label": "Latest menu sync job",
                "value": _format_utc(
                    await _latest_created_at(session=session, model=MenuSyncJobModel)
                ),
            },
            {
                "label": "Latest macro sync job",
                "value": _format_utc(
                    await _latest_created_at(session=session, model=MacroSyncJobModel)
                ),
            },
            {
                "label": "Latest LLM run",
                "value": _format_utc(
                    await _latest_created_at(session=session, model=RunModel)
                ),
            },
        ]

        alerts: list[str] = []
        if venues_needing_resolution > 0:
            alerts.append(
                f"{_format_count(venues_needing_resolution)} venues still need a "
                "resolved menu URL."
            )
        if menu_sync_failed > 0:
            alerts.append(
                f"{_format_count(menu_sync_failed)} menu sync jobs are currently "
                "failed."
            )
        if macro_sync_failed > 0:
            alerts.append(
                f"{_format_count(macro_sync_failed)} macro sync jobs need attention."
            )
        if run_failed > 0:
            alerts.append(f"{_format_count(run_failed)} LLM runs ended with an error.")
        if not alerts:
            alerts.append("No active blockers detected in this dashboard snapshot.")

        users_submeta = (
            f"{_format_count(users_logged_in_week)} logged in during the last 7 days"
        )
        menu_item_failed = _format_count(menu_item_status_counts.get("failed", 0))
        menu_item_pending = _format_count(menu_item_status_counts.get("pending", 0))
        menu_item_submeta = f"{menu_item_failed} failed | {menu_item_pending} pending"
        average_latency_value = (
            _format_count(average_latency_ms)
            if average_latency_ms is not None
            else "N/A"
        )
        average_latency_label = f"Avg latency: {average_latency_value} ms"

        context = {
            "title": self.title(request),
            "generated_at": _format_utc(now),
            "overview_cards": [
                {
                    "key": "users",
                    "label": "Active users",
                    "value": _format_count(users_active),
                    "meta": (
                        f"{_format_count(users_total)} total | "
                        f"{_format_count(users_admin)} admins"
                    ),
                    "submeta": users_submeta,
                    "icon": "fa fa-users",
                    "tone": "blue",
                    "url": _list_url("user"),
                },
                {
                    "key": "venues",
                    "label": "Tracked venues",
                    "value": _format_count(venues_total),
                    "meta": (
                        f"{_format_count(venues_ready)} ready for macro sync | "
                        f"{_format_count(venues_menu_url)} with menu URL"
                    ),
                    "submeta": (
                        f"{_format_count(venues_resolved_url)} resolved URLs | "
                        f"avg rating {_format_float(venues_avg_rating)}"
                    ),
                    "icon": "fa fa-map-marker",
                    "tone": "green",
                    "url": _list_url("venue"),
                },
                {
                    "key": "menu-items",
                    "label": "Menu items",
                    "value": _format_count(menu_items_total),
                    "meta": (
                        f"{macro_coverage_rate}% macro coverage | "
                        f"{_format_count(menu_item_ready_total)} computed or validated"
                    ),
                    "submeta": menu_item_submeta,
                    "icon": "fa fa-cutlery",
                    "tone": "teal",
                    "url": _list_url("menu-item"),
                },
                {
                    "key": "search-regions",
                    "label": "Search regions",
                    "value": _format_count(search_regions_total),
                    "meta": "Coverage map and region geometry",
                    "submeta": "Use this to track geographic expansion",
                    "icon": "fa fa-map",
                    "tone": "indigo",
                    "url": _custom_view_url("/coverage-map"),
                },
                {
                    "key": "menu-sync",
                    "label": "Menu sync jobs",
                    "value": _format_count(menu_sync_total),
                    "meta": (
                        f"{menu_sync_success_rate}% success rate | "
                        f"{_format_count(menu_sync_queue)} in progress"
                    ),
                    "submeta": f"{_format_count(menu_sync_failed)} failed",
                    "icon": "fa fa-refresh",
                    "tone": "amber",
                    "url": _list_url("menu-sync-job"),
                },
                {
                    "key": "llm-runs",
                    "label": "LLM runs",
                    "value": _format_count(runs_total),
                    "meta": (
                        f"{run_success_rate}% success rate | "
                        f"{_format_count(run_queue)} pending"
                    ),
                    "submeta": average_latency_label,
                    "icon": "fa fa-robot",
                    "tone": "violet",
                    "url": _list_url("run"),
                },
            ],
            "pipeline_cards": [
                {
                    "key": "menu-sync",
                    "label": "Menu sync pipeline",
                    "total": menu_sync_total,
                    "success_label": "Synced",
                    "success": menu_sync_synced,
                    "success_rate": menu_sync_success_rate,
                    "queue": menu_sync_queue,
                    "failed": menu_sync_failed,
                    "tone": _health_tone(
                        success_rate=menu_sync_success_rate,
                        failed=menu_sync_failed,
                        total=menu_sync_total,
                    ),
                    "url": _list_url("menu-sync-job"),
                },
                {
                    "key": "macro-sync",
                    "label": "Macro sync pipeline",
                    "total": macro_sync_total,
                    "success_label": "Synced",
                    "success": macro_sync_synced,
                    "success_rate": macro_sync_success_rate,
                    "queue": macro_sync_queue,
                    "failed": macro_sync_failed,
                    "tone": _health_tone(
                        success_rate=macro_sync_success_rate,
                        failed=macro_sync_failed,
                        total=macro_sync_total,
                    ),
                    "url": _list_url("macro-sync-job"),
                },
                {
                    "key": "llm-runs",
                    "label": "LLM run reliability",
                    "total": runs_total,
                    "success_label": "Success",
                    "success": run_success,
                    "success_rate": run_success_rate,
                    "queue": run_queue,
                    "failed": run_failed,
                    "tone": _health_tone(
                        success_rate=run_success_rate,
                        failed=run_failed,
                        total=runs_total,
                    ),
                    "url": _list_url("run"),
                },
            ],
            "alerts": alerts,
            "status_panels": [
                {
                    "key": "menu-items",
                    "title": "Menu item macro status",
                    "total": menu_items_total,
                    "rows": _status_rows(
                        counts=menu_item_status_counts,
                        total=menu_items_total,
                        order=_MENU_ITEM_STATUS_ORDER,
                        labels=_MENU_ITEM_STATUS_LABELS,
                        tones=_MENU_ITEM_STATUS_TONES,
                    ),
                },
                {
                    "key": "menu-sync-jobs",
                    "title": "Menu sync status",
                    "total": menu_sync_total,
                    "rows": _status_rows(
                        counts=menu_sync_status_counts,
                        total=menu_sync_total,
                        order=_MENU_SYNC_STATUS_ORDER,
                        labels=_MENU_SYNC_STATUS_LABELS,
                        tones=_MENU_SYNC_STATUS_TONES,
                    ),
                },
                {
                    "key": "macro-sync-jobs",
                    "title": "Macro sync status",
                    "total": macro_sync_total,
                    "rows": _status_rows(
                        counts=macro_sync_status_counts,
                        total=macro_sync_total,
                        order=_MACRO_SYNC_STATUS_ORDER,
                        labels=_MACRO_SYNC_STATUS_LABELS,
                        tones=_MACRO_SYNC_STATUS_TONES,
                    ),
                },
                {
                    "key": "runs",
                    "title": "LLM run status",
                    "total": runs_total,
                    "rows": _status_rows(
                        counts=run_status_counts,
                        total=runs_total,
                        order=_RUN_STATUS_ORDER,
                        labels=_RUN_STATUS_LABELS,
                        tones=_RUN_STATUS_TONES,
                    ),
                },
            ],
            "top_features": top_features,
            "venue_categories": venue_categories,
            "recent_activity": recent_activity,
            "latest_events": latest_events,
        }
        return templates.TemplateResponse(
            request=request,
            name=self.template_path,
            context=context,
        )


index_view = DashboardAdminView(
    label="Dashboard",
    icon="fa fa-chart-line",
    path="/",
    template_path="dashboard.html",
    add_to_menu=True,
)
