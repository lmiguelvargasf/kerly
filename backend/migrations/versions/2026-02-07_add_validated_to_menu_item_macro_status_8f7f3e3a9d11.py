"""add_validated_to_menu_item_macro_status

Revision ID: 8f7f3e3a9d11
Revises: 6f41c6d31a2b
Create Date: 2026-02-07 15:40:00.000000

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
revision = "8f7f3e3a9d11"
down_revision = "6f41c6d31a2b"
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
    op.execute("ALTER TYPE menu_item_macro_status ADD VALUE IF NOT EXISTS 'validated'")


def schema_downgrades() -> None:
    """schema downgrade migrations go here."""
    op.execute("ALTER TABLE menu_item ALTER COLUMN macro_status DROP DEFAULT")
    op.execute("ALTER TYPE menu_item_macro_status RENAME TO menu_item_macro_status_old")
    op.execute(
        "CREATE TYPE menu_item_macro_status AS ENUM ('pending', 'computed', 'failed')"
    )
    op.execute(
        "ALTER TABLE menu_item "
        "ALTER COLUMN macro_status TYPE menu_item_macro_status "
        "USING macro_status::text::menu_item_macro_status"
    )
    op.execute(
        "ALTER TABLE menu_item "
        "ALTER COLUMN macro_status SET DEFAULT 'pending'::menu_item_macro_status"
    )
    op.execute("DROP TYPE menu_item_macro_status_old")


def data_upgrades() -> None:
    """Add any optional data upgrade migrations here!"""


def data_downgrades() -> None:
    """Add any optional data downgrade migrations here!"""
    op.execute(
        "UPDATE menu_item "
        "SET macro_status = 'computed' "
        "WHERE macro_status = 'validated'"
    )
