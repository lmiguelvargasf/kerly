"""remove_yelp_url_resolution_method

Revision ID: 7c0e2b60e0c9
Revises: a89f7701fda5
Create Date: 2026-01-29 22:27:48.359805

"""

import warnings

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
revision = "7c0e2b60e0c9"
down_revision = "a89f7701fda5"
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
    op.execute(
        "UPDATE menu_sync_job SET url_resolution_method = NULL "
        "WHERE url_resolution_method = 'yelp'"
    )
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE menu_sync_url_resolution_method_new AS ENUM (
                'search',
                'manual'
            );
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
        """
    )
    op.execute(
        "ALTER TABLE menu_sync_job "
        "ALTER COLUMN url_resolution_method "
        "TYPE menu_sync_url_resolution_method_new "
        "USING url_resolution_method::text::menu_sync_url_resolution_method_new"
    )
    op.execute("DROP TYPE IF EXISTS menu_sync_url_resolution_method")
    op.execute(
        "ALTER TYPE menu_sync_url_resolution_method_new "
        "RENAME TO menu_sync_url_resolution_method"
    )


def schema_downgrades() -> None:
    """schema downgrade migrations go here."""
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE menu_sync_url_resolution_method_old AS ENUM (
                'yelp',
                'search',
                'manual'
            );
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
        """
    )
    op.execute(
        "ALTER TABLE menu_sync_job "
        "ALTER COLUMN url_resolution_method "
        "TYPE menu_sync_url_resolution_method_old "
        "USING url_resolution_method::text::menu_sync_url_resolution_method_old"
    )
    op.execute("DROP TYPE IF EXISTS menu_sync_url_resolution_method")
    op.execute(
        "ALTER TYPE menu_sync_url_resolution_method_old "
        "RENAME TO menu_sync_url_resolution_method"
    )


def data_upgrades() -> None:
    """Add any optional data upgrade migrations here!"""


def data_downgrades() -> None:
    """Add any optional data downgrade migrations here!"""
