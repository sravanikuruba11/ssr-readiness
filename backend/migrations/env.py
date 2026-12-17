"""
Alembic environment configuration.

Normal usage (CLI):
  - Reads DATABASE_URL from the environment (falls back to the same SQLite
    default used by app.database so local development works without any setup).

Testing usage:
  - Callers may inject a live SQLAlchemy connection by setting
    config.attributes["connection"] before calling command.upgrade/downgrade.
    When that attribute is present, env.py skips engine_from_config and uses
    the provided connection directly.  This lets tests run migrations against
    an in-memory SQLite engine without touching the filesystem.
"""
import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# Make sure the backend package root is on sys.path when running migrations
# from a directory other than backend/.
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Import all models so that Base.metadata is fully populated before Alembic
# inspects it.  The models register themselves on Base when imported.
from app.database import Base  # noqa: E402
import app.models.persistence  # noqa: E402, F401  (side-effect: registers models)

# ---------------------------------------------------------------------------
# Alembic Config object (gives access to alembic.ini values)
# ---------------------------------------------------------------------------
config = context.config

# Apply Python logging config from alembic.ini if present.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Point Alembic at our model metadata for --autogenerate support.
target_metadata = Base.metadata

# ---------------------------------------------------------------------------
# Database URL (used only when no injected connection is present)
# ---------------------------------------------------------------------------
# Prefer the value already set on the config (e.g. by tests via
# cfg.set_main_option("sqlalchemy.url", ...)) over the environment variable.
_config_url = config.get_main_option("sqlalchemy.url")
if _config_url:
    DATABASE_URL = _config_url
else:
    _raw_url = os.getenv("DATABASE_URL", "sqlite:///./ssr_readiness.db")
    if _raw_url.startswith("postgres://"):
        _raw_url = _raw_url.replace("postgres://", "postgresql+psycopg://", 1)
    elif _raw_url.startswith("postgresql://"):
        _raw_url = _raw_url.replace("postgresql://", "postgresql+psycopg://", 1)
    DATABASE_URL = _raw_url


# ---------------------------------------------------------------------------
# Offline mode — emit SQL to stdout / a file without a live connection
# ---------------------------------------------------------------------------
def run_migrations_offline() -> None:
    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


# ---------------------------------------------------------------------------
# Online mode — apply migrations against a live database connection
# ---------------------------------------------------------------------------
def run_migrations_online() -> None:
    # Allow tests (and other callers) to inject a pre-existing connection so
    # that migrations run inside the caller's transaction / engine.
    injected_connection = config.attributes.get("connection", None)

    if injected_connection is not None:
        context.configure(
            connection=injected_connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    else:
        configuration = config.get_section(config.config_ini_section, {})
        configuration["sqlalchemy.url"] = DATABASE_URL
        connectable = engine_from_config(
            configuration,
            prefix="sqlalchemy.",
            poolclass=pool.NullPool,
        )
        with connectable.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )
            with context.begin_transaction():
                context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
