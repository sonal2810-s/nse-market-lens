"""Migrate local PostgreSQL data into Neon (or reload directly via yfinance) and verify counts."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine
from sqlalchemy.schema import MetaData, Table

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analytics.build_models import build_models
from analytics.run_analytics import run_analytics
from ingestion.config import get_settings, redact_database_url
from ingestion.db import create_db_engine
from ingestion.ingest import run_ingestion
from scripts.apply_sql import apply_sql_scripts

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

TABLES_TO_VERIFY = (
    "raw.raw_prices",
    "raw.ingestion_runs",
    "raw.dq_log",
    "marts.dim_stock",
    "marts.dim_date",
    "marts.fact_daily_price",
    "marts.fact_daily_metrics",
    "marts.stock_performance_summary",
    "marts.sector_performance",
    "marts.stock_correlation_matrix",
    "marts.golden_cross_signals",
    "marts.golden_cross_backtest_summary",
    "marts.golden_cross_equity_curve",
)


def _local_url_from_settings() -> str:
    cfg = get_settings()
    return (
        f"postgresql+psycopg2://{quote_plus(cfg.postgres_user)}:{quote_plus(cfg.postgres_password)}"
        f"@{cfg.postgres_host}:{cfg.postgres_port}/{cfg.postgres_db}"
    )


def _copy_raw_tables(src_engine: Engine, dst_engine: Engine, chunk_size: int = 2000) -> dict[str, int]:
    """Copy raw.raw_prices, raw.ingestion_runs, and raw.dq_log idempotently to target DB."""
    counts: dict[str, int] = {}

    # 1. raw_prices
    prices_df = pd.read_sql(
        "SELECT ticker, trade_date, open, high, low, close, adj_close, volume, ingested_at FROM raw.raw_prices",
        src_engine,
    )
    if not prices_df.empty:
        meta = MetaData(schema="raw")
        tbl = Table("raw_prices", meta, autoload_with=dst_engine)
        rows = prices_df.to_dict(orient="records")
        with dst_engine.begin() as conn:
            for i in range(0, len(rows), chunk_size):
                batch = rows[i : i + chunk_size]
                stmt = pg_insert(tbl).values(batch).on_conflict_do_nothing(
                    constraint="uq_raw_prices_ticker_date"
                )
                conn.execute(stmt)
    counts["raw.raw_prices"] = len(prices_df)

    # 2. ingestion_runs
    runs_df = pd.read_sql(
        """
        SELECT run_id::text AS run_id, started_at, finished_at, status,
               tickers_attempted, tickers_succeeded, tickers_failed, rows_upserted, notes
        FROM raw.ingestion_runs
        """,
        src_engine,
    )
    if not runs_df.empty:
        with dst_engine.begin() as conn:
            conn.execute(
                text("""
                    INSERT INTO raw.ingestion_runs (
                        run_id, started_at, finished_at, status,
                        tickers_attempted, tickers_succeeded, tickers_failed,
                        rows_upserted, notes
                    ) VALUES (
                        CAST(:run_id AS uuid), :started_at, :finished_at, :status,
                        :tickers_attempted, :tickers_succeeded, :tickers_failed,
                        :rows_upserted, :notes
                    )
                    ON CONFLICT (run_id) DO NOTHING
                """),
                runs_df.to_dict(orient="records"),
            )
    counts["raw.ingestion_runs"] = len(runs_df)

    # 3. dq_log
    dq_df = pd.read_sql(
        "SELECT run_id::text AS run_id, run_timestamp, ticker, check_name, status, failed_rows, details FROM raw.dq_log",
        src_engine,
    )
    if not dq_df.empty:
        with dst_engine.begin() as conn:
            existing = conn.execute(text("SELECT COUNT(*) FROM raw.dq_log")).scalar() or 0
            if existing == 0:
                conn.execute(
                    text("""
                        INSERT INTO raw.dq_log (
                            run_id, run_timestamp, ticker, check_name, status, failed_rows, details
                        ) VALUES (
                            CAST(:run_id AS uuid), :run_timestamp, :ticker, :check_name,
                            :status, :failed_rows, :details
                        )
                    """),
                    dq_df.to_dict(orient="records"),
                )
    counts["raw.dq_log"] = len(dq_df)
    return counts


def collect_table_counts(engine: Engine) -> dict[str, int]:
    """Return row counts for all raw and marts tables."""
    out: dict[str, int] = {}
    with engine.connect() as conn:
        for tbl in TABLES_TO_VERIFY:
            out[tbl] = int(conn.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar() or 0)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate or reload NSE Market Lens into Neon Postgres.")
    parser.add_argument(
        "--mode",
        choices=["migrate", "reload"],
        default="migrate",
        help="'migrate' copies raw tables from local Postgres; 'reload' fetches fresh from yfinance.",
    )
    args = parser.parse_args()

    cfg = get_settings()
    logger.info("Target direct DB: %s", redact_database_url(cfg.direct_database_url))

    apply_sql_scripts(database_url=cfg.direct_database_url, up_to=5)
    dst_engine = create_db_engine(cfg, direct=True)

    if args.mode == "migrate":
        src_url = _local_url_from_settings()
        logger.info("Migrating raw data from local Postgres (%s)...", redact_database_url(src_url))
        src_engine = create_db_engine(cfg, url_override=src_url)
        copied = _copy_raw_tables(src_engine, dst_engine)
        logger.info("Copied raw rows from local Postgres: %s", copied)
        build_models(cfg)
        run_analytics(cfg)
    else:
        logger.info("Reloading full history directly from yfinance into target DB...")
        result = run_ingestion(cfg)
        if result["status"] == "FAILED":
            raise RuntimeError("Ingestion failed against target DB.")
        build_models(cfg)
        run_analytics(cfg)

    dst_counts = collect_table_counts(dst_engine)
    logger.info("=== Target DB Row Counts ===")
    for tbl, cnt in dst_counts.items():
        logger.info("  %-36s : %d", tbl, cnt)


if __name__ == "__main__":
    main()
