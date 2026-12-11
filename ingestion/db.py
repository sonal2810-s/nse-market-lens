"""Database connection, engine management, and SQL execution helpers."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from ingestion.config import Settings, get_settings, normalize_postgres_url


def create_db_engine(
    settings: Settings | None = None,
    *,
    direct: bool = False,
    url_override: str | None = None,
) -> Engine:
    """Create a SQLAlchemy engine.

    Uses the pooled URL (`database_url`) by default for web/app reads, or the
    direct/unpooled URL (`direct_database_url`) when `direct=True` for
    ingestion, SQL migrations, and temp-table analytics workloads.
    """
    cfg = settings or get_settings()
    if url_override:
        target_url = normalize_postgres_url(url_override)
    else:
        target_url = cfg.direct_database_url if direct else cfg.database_url

    return create_engine(
        target_url,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=5,
        max_overflow=10,
        future=True,
    )


def run_sql_file(engine: Engine, sql_path: Path) -> None:
    """Execute a SQL file against the database inside a transaction."""
    sql_text = sql_path.read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.exec_driver_sql(sql_text)


def verify_connection(engine: Engine) -> bool:
    """Return True if the database responds to a simple health query."""
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1")).scalar()
        return result == 1
