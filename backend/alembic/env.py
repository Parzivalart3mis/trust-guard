import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from app.config import settings
from app.models.base import Base

# Import all models to ensure they're registered
from app.models.report import Report
from app.models.triage_result import TriageResult
from app.models.policy_document import PolicyDocument
from app.models.policy_chunk import PolicyChunk
from app.models.audit_log import AuditLog
from app.models.user_report_history import UserReportHistory

# this is the Alembic Config object
config = context.config

# Override sqlalchemy.url with our settings (normalised to the asyncpg driver).
# `%` is configparser's interpolation character, so any percent-encoding in the
# password has to be escaped or alembic raises InterpolationSyntaxError.
config.set_main_option("sqlalchemy.url", settings.async_database_url.replace("%", "%%"))

# Interpret the config file for Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here for 'autogenerate' support
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations in 'online' mode."""
    connect_args = {}
    if not settings.is_sqlite:
        # Pooled endpoints (Neon's `-pooler` host, Supabase's transaction
        # pooler) run pgbouncer, which multiplexes sessions and breaks
        # asyncpg's prepared statements with DuplicatePreparedStatementError.
        connect_args["statement_cache_size"] = 0

    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
