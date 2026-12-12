"""Apply numbered SQL schema & transform scripts (sql/01..05) against a target PostgreSQL DB."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ingestion.config import get_settings, redact_database_url
from ingestion.db import create_db_engine, run_sql_file

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

SQL_FILES_ORDER = (
    "01_raw.sql",
    "02_staging.sql",
    "03_marts_schema.sql",
    "04_marts_load.sql",
    "05_analytics_marts.sql",
    "06_powerbi_views.sql",
)


def apply_sql_scripts(database_url: str | None = None, up_to: int = 6) -> list[str]:
    """Execute SQL files 01..up_to against the target database using a direct connection."""
    cfg = get_settings()
    target_url = database_url or cfg.direct_database_url
    logger.info("Applying SQL scripts 01..%02d to %s", up_to, redact_database_url(target_url))

    engine = create_db_engine(cfg, direct=True, url_override=target_url)
    sql_dir = PROJECT_ROOT / "sql"
    applied: list[str] = []

    for idx, filename in enumerate(SQL_FILES_ORDER, start=1):
        if idx > up_to:
            break
        sql_path = sql_dir / filename
        if not sql_path.exists():
            raise FileNotFoundError(f"Missing SQL file: {sql_path}")
        logger.info("Running %s...", filename)
        run_sql_file(engine, sql_path)
        applied.append(filename)

    logger.info("Applied %d SQL file(s) successfully.", len(applied))
    return applied


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply sql/01..05 to a target PostgreSQL database.")
    parser.add_argument(
        "--database-url",
        default=None,
        help="Optional target Postgres URL (defaults to DATABASE_URL_UNPOOLED / DATABASE_URL / local).",
    )
    parser.add_argument(
        "--up-to",
        type=int,
        default=6,
        choices=[1, 2, 3, 4, 5, 6],
        help="Apply numbered scripts up to this step (default: 6).",
    )
    args = parser.parse_args()
    apply_sql_scripts(database_url=args.database_url, up_to=args.up_to)


if __name__ == "__main__":
    main()
