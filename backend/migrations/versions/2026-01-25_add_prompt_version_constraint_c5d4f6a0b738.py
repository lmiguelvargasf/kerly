"""Add prompt version positive constraint

Revision ID: c5d4f6a0b738
Revises: fdaff9e98cc2
Create Date: 2026-02-15 00:00:00.000000

"""

import warnings
from typing import TYPE_CHECKING

from alembic import op

if TYPE_CHECKING:
    pass

__all__ = [
    "downgrade",
    "schema_downgrades",
    "schema_upgrades",
    "upgrade",
]

revision = "c5d4f6a0b738"
down_revision = "fdaff9e98cc2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Upgrade schema."""

    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning)
        with op.get_context().autocommit_block():
            schema_upgrades()


def downgrade() -> None:
    """Downgrade schema."""

    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning)
        with op.get_context().autocommit_block():
            schema_downgrades()


def schema_upgrades() -> None:
    """Apply schema upgrades."""

    op.create_check_constraint(
        "ck_prompt_ck_prompt_version_positive",
        "prompt",
        "version > 0",
    )


def schema_downgrades() -> None:
    """Revert schema upgrades."""

    op.drop_constraint(
        "ck_prompt_ck_prompt_version_positive",
        "prompt",
        type_="check",
    )
