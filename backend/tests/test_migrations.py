"""
Tests for Alembic migration correctness.

Verifies:
  - upgrade head creates all expected tables and indexes.
  - downgrade base removes all application tables cleanly.
  - upgrade → downgrade → upgrade round-trip leaves the schema consistent.
  - The migration head matches the SQLAlchemy model metadata (no schema drift).

The migrations are executed against an in-memory SQLite engine by injecting
the connection via config.attributes["connection"] — the standard Alembic
testing pattern supported by migrations/env.py.
"""
import os
import logging

import pytest
from alembic import command
from alembic.config import Config
from alembic.autogenerate import produce_migrations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import StaticPool

# Silence alembic INFO noise in test output
logging.getLogger("alembic").setLevel(logging.WARNING)

BACKEND_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))

EXPECTED_APP_TABLES = {"users", "auth_sessions", "analysis_records", "leads"}
EXPECTED_INDEXES = {
    "users":            ["ix_users_email"],
    "auth_sessions":    ["ix_auth_sessions_user_id"],
    "analysis_records": ["ix_analysis_records_institution_name"],
    "leads":            ["ix_leads_official_email"],
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _fresh_engine():
    """Return a fresh in-memory SQLite engine."""
    return create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )


def _alembic_cfg() -> Config:
    cfg = Config()
    cfg.set_main_option(
        "script_location", os.path.join(BACKEND_DIR, "migrations")
    )
    return cfg


def _upgrade(engine, revision: str = "head") -> None:
    cfg = _alembic_cfg()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, revision)


def _downgrade(engine, revision: str = "base") -> None:
    cfg = _alembic_cfg()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, revision)


# ---------------------------------------------------------------------------
# tests
# ---------------------------------------------------------------------------

def test_upgrade_creates_all_application_tables():
    engine = _fresh_engine()
    _upgrade(engine)

    inspector = inspect(engine)
    actual = set(inspector.get_table_names())
    missing = EXPECTED_APP_TABLES - actual
    assert not missing, f"Tables missing after upgrade: {missing}"
    engine.dispose()


def test_upgrade_creates_alembic_version_table():
    engine = _fresh_engine()
    _upgrade(engine)

    inspector = inspect(engine)
    assert "alembic_version" in inspector.get_table_names()
    engine.dispose()


def test_upgrade_creates_expected_indexes():
    engine = _fresh_engine()
    _upgrade(engine)

    inspector = inspect(engine)
    for table, expected_idxs in EXPECTED_INDEXES.items():
        actual_idxs = {idx["name"] for idx in inspector.get_indexes(table)}
        for idx_name in expected_idxs:
            assert idx_name in actual_idxs, (
                f"Index '{idx_name}' missing from table '{table}' after upgrade"
            )
    engine.dispose()


def test_downgrade_removes_all_application_tables():
    engine = _fresh_engine()
    _upgrade(engine)
    _downgrade(engine)

    inspector = inspect(engine)
    remaining = set(inspector.get_table_names()) & EXPECTED_APP_TABLES
    assert not remaining, f"Tables still present after downgrade: {remaining}"
    engine.dispose()


def test_upgrade_downgrade_upgrade_round_trip():
    engine = _fresh_engine()

    _upgrade(engine)
    _downgrade(engine)
    _upgrade(engine)

    inspector = inspect(engine)
    actual = set(inspector.get_table_names())
    missing = EXPECTED_APP_TABLES - actual
    assert not missing, f"Tables missing after round-trip upgrade: {missing}"
    engine.dispose()


def test_migration_head_matches_model_metadata():
    """
    After upgrade to head, autogenerate must detect zero differences between
    the live schema and the SQLAlchemy model metadata.  Any drift means a
    model change was not captured in a migration.
    """
    from app.database import Base
    import app.models.persistence  # noqa: F401

    engine = _fresh_engine()
    _upgrade(engine)

    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn)
        script = produce_migrations(ctx, Base.metadata)

    diffs = script.upgrade_ops.ops
    assert len(diffs) == 0, (
        f"Schema drift: {len(diffs)} difference(s) between migration head and "
        f"model metadata.\nRun: alembic revision --autogenerate -m 'fix drift'\n"
        f"Diffs: {diffs}"
    )
    engine.dispose()
