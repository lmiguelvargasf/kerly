from enum import Enum

from sqlalchemy import Enum as SAEnum


def sa_enum_from_values(enum_cls: type[Enum], name: str) -> SAEnum:
    return SAEnum(
        enum_cls,
        name=name,
        values_callable=lambda enum_values: [member.value for member in enum_values],
    )
