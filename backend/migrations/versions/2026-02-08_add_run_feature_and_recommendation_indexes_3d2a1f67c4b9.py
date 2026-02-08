"""add_run_feature_and_recommendation_indexes

Revision ID: 3d2a1f67c4b9
Revises: 8f7f3e3a9d11
Create Date: 2026-02-08 15:00:00.000000

"""

import warnings
from typing import TYPE_CHECKING

import sqlalchemy as sa
from advanced_alchemy.types import (
    GUID,
    ORA_JSONB,
    DateTimeUTC,
    EncryptedString,
    EncryptedText,
    FernetBackend,
    PasswordHash,
    StoredObject,
)
from advanced_alchemy.types.encrypted_string import PGCryptoBackend
from advanced_alchemy.types.password_hash.argon2 import Argon2Hasher
from advanced_alchemy.types.password_hash.passlib import PasslibHasher
from advanced_alchemy.types.password_hash.pwdlib import PwdlibHasher
from alembic import op

if TYPE_CHECKING:
    pass

__all__ = [
    "data_downgrades",
    "data_upgrades",
    "downgrade",
    "schema_downgrades",
    "schema_upgrades",
    "upgrade",
]

sa.GUID = GUID
sa.DateTimeUTC = DateTimeUTC
sa.ORA_JSONB = ORA_JSONB
sa.EncryptedString = EncryptedString
sa.EncryptedText = EncryptedText
sa.StoredObject = StoredObject
sa.PasswordHash = PasswordHash
sa.Argon2Hasher = Argon2Hasher
sa.PasslibHasher = PasslibHasher
sa.PwdlibHasher = PwdlibHasher
sa.FernetBackend = FernetBackend
sa.PGCryptoBackend = PGCryptoBackend

# revision identifiers, used by Alembic.
revision = "3d2a1f67c4b9"
down_revision = "8f7f3e3a9d11"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning)
        with op.get_context().autocommit_block():
            schema_upgrades()
            data_upgrades()


def downgrade() -> None:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning)
        with op.get_context().autocommit_block():
            data_downgrades()
            schema_downgrades()


def schema_upgrades() -> None:
    """schema upgrade migrations go here."""
    with op.batch_alter_table("run", schema=None) as batch_op:
        batch_op.add_column(sa.Column("feature", sa.String(length=64), nullable=True))
        batch_op.create_index("ix_run_feature", ["feature"], unique=False)

    with op.batch_alter_table("venue", schema=None) as batch_op:
        batch_op.create_index(
            "ix_venue_latitude_longitude", ["latitude", "longitude"], unique=False
        )

    with op.batch_alter_table("menu_item", schema=None) as batch_op:
        batch_op.create_index(
            "ix_menu_item_macro_status_venue_id",
            ["macro_status", "venue_id"],
            unique=False,
        )


def schema_downgrades() -> None:
    """schema downgrade migrations go here."""
    with op.batch_alter_table("menu_item", schema=None) as batch_op:
        batch_op.drop_index("ix_menu_item_macro_status_venue_id", if_exists=True)

    with op.batch_alter_table("venue", schema=None) as batch_op:
        batch_op.drop_index("ix_venue_latitude_longitude", if_exists=True)

    with op.batch_alter_table("run", schema=None) as batch_op:
        batch_op.drop_index("ix_run_feature", if_exists=True)
        batch_op.drop_column("feature")


def data_upgrades() -> None:
    """Add any optional data upgrade migrations here!"""


def data_downgrades() -> None:
    """Add any optional data downgrade migrations here!"""
