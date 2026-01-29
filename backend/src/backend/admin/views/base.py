from typing import Any

from starlette_admin.contrib.sqla import ModelView
from starlette_admin.contrib.sqla.converters import BaseSQLAModelConverter

from backend.admin.converters import ValueEnumModelConverter


class BaseModelView(ModelView):
    def __init__(
        self,
        model: type[Any],
        icon: str | None = None,
        name: str | None = None,
        label: str | None = None,
        identity: str | None = None,
        converter: BaseSQLAModelConverter | None = None,
    ) -> None:
        super().__init__(
            model=model,
            icon=icon,
            name=name,
            label=label,
            identity=identity,
            converter=converter or ValueEnumModelConverter(),
        )
