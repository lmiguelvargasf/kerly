from starlette_admin.contrib.sqla.converters import ModelConverter
from starlette_admin.converters import converts
from starlette_admin.fields import BaseField

from backend.admin.fields import ValueEnumField


class EnumClassMissingError(TypeError):
    """Enum type is missing enum_class."""


class ValueEnumModelConverter(ModelConverter):
    @converts("Enum")
    def conv_enum(self, *args, **kwargs) -> BaseField:  # noqa: ANN002, ANN003
        enum_type = kwargs["type"]
        if not hasattr(enum_type, "enum_class"):
            raise EnumClassMissingError
        return ValueEnumField(
            **self._field_common(*args, **kwargs),
            enum=enum_type.enum_class,
        )
