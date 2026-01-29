"""rename_menu_sync_status_values

Revision ID: a89f7701fda5
Revises: 4b387741ef8f
Create Date: 2026-01-29 11:08:17.088787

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
revision = "a89f7701fda5"
down_revision = "4b387741ef8f"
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
    with op.batch_alter_table("menu_sync_job", schema=None) as batch_op:
        batch_op.drop_constraint(
            op.f("ck_menu_sync_job_ck_menu_sync_final_url_when_validated_or_later"),
            type_="check",
        )
        batch_op.drop_constraint(
            op.f("ck_menu_sync_job_ck_menu_sync_no_menu_url_has_no_final_url"),
            type_="check",
        )

    op.execute(
        "ALTER TYPE menu_sync_status RENAME VALUE 'url_validated' TO 'url_resolved'"
    )
    op.execute(
        "ALTER TYPE menu_sync_status RENAME VALUE 'no_menu_url' TO 'no_url_found'"
    )

    with op.batch_alter_table("menu_sync_job", schema=None) as batch_op:
        batch_op.create_check_constraint(
            op.f("ck_menu_sync_job_ck_menu_sync_final_url_when_validated_or_later"),
            "(status NOT IN ('url_resolved','extracted','synced')) OR "
            "(final_url IS NOT NULL)",
        )
        batch_op.create_check_constraint(
            op.f("ck_menu_sync_job_ck_menu_sync_no_menu_url_has_no_final_url"),
            "(status <> 'no_url_found') OR (final_url IS NULL)",
        )


def schema_downgrades() -> None:
    """schema downgrade migrations go here."""
    with op.batch_alter_table("menu_sync_job", schema=None) as batch_op:
        batch_op.drop_constraint(
            op.f("ck_menu_sync_job_ck_menu_sync_final_url_when_validated_or_later"),
            type_="check",
        )
        batch_op.drop_constraint(
            op.f("ck_menu_sync_job_ck_menu_sync_no_menu_url_has_no_final_url"),
            type_="check",
        )

    op.execute(
        "ALTER TYPE menu_sync_status RENAME VALUE 'url_resolved' TO 'url_validated'"
    )
    op.execute(
        "ALTER TYPE menu_sync_status RENAME VALUE 'no_url_found' TO 'no_menu_url'"
    )

    with op.batch_alter_table("menu_sync_job", schema=None) as batch_op:
        batch_op.create_check_constraint(
            op.f("ck_menu_sync_job_ck_menu_sync_final_url_when_validated_or_later"),
            "(status NOT IN ('url_validated','extracted','synced')) OR "
            "(final_url IS NOT NULL)",
        )
        batch_op.create_check_constraint(
            op.f("ck_menu_sync_job_ck_menu_sync_no_menu_url_has_no_final_url"),
            "(status <> 'no_menu_url') OR (final_url IS NULL)",
        )


def data_upgrades() -> None:
    """Add any optional data upgrade migrations here!"""


def data_downgrades() -> None:
    """Add any optional data downgrade migrations here!"""
