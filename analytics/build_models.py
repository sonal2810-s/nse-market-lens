"""Build SQL staging and star schema marts, then backfill RSI and drawdown via pandas."""

from __future__ import annotations

import logging
import sys

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from analytics.metrics import compute_drawdown, compute_rsi
from ingestion.config import PROJECT_ROOT, STOCK_UNIVERSE, Settings, get_settings
from ingestion.db import create_db_engine, run_sql_file

logger = logging.getLogger(__name__)


def configure_logging(level: str = "INFO") -> None:
    """Configure timestamped stdout logging."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )


def upsert_dim_stock(engine: Engine) -> int:
    """Upsert static stock metadata from STOCK_UNIVERSE into marts.dim_stock."""
    sql = text("""
        INSERT INTO marts.dim_stock (ticker, company_name, sector, industry, is_benchmark, updated_at)
        VALUES (:ticker, :company_name, :sector, :industry, :is_benchmark, NOW())
        ON CONFLICT (ticker) DO UPDATE SET
            company_name = EXCLUDED.company_name,
            sector = EXCLUDED.sector,
            industry = EXCLUDED.industry,
            is_benchmark = EXCLUDED.is_benchmark,
            updated_at = NOW()
    """)
    payload = [
        {
            "ticker": s.ticker,
            "company_name": s.company_name,
            "sector": s.sector,
            "industry": s.industry,
            "is_benchmark": s.is_benchmark,
        }
        for s in STOCK_UNIVERSE
    ]
    with engine.begin() as conn:
        conn.execute(sql, payload)
    return len(payload)


def backfill_rsi_and_drawdown(engine: Engine, chunk_size: int = 2000) -> int:
    """Compute RSI(14) and rolling drawdown in pandas and write them back to marts.fact_daily_metrics."""
    query = """
        SELECT
            fp.stock_key,
            fp.date_key,
            dd.date AS trade_date,
            fp.close
        FROM marts.fact_daily_price fp
        JOIN marts.dim_date dd ON dd.date_key = fp.date_key
        ORDER BY fp.stock_key, dd.date
    """
    df = pd.read_sql(query, engine)
    if df.empty:
        logger.warning("No rows in marts.fact_daily_price to compute RSI/drawdown.")
        return 0

    df["rsi_14"] = (
        df.groupby("stock_key", group_keys=False)["close"]
        .apply(lambda s: compute_rsi(s, period=14))
    )
    df["drawdown"] = (
        df.groupby("stock_key", group_keys=False)["close"]
        .apply(compute_drawdown)
    )

    records = [
        {
            "stock_key": int(row.stock_key),
            "date_key": int(row.date_key),
            "rsi_14": None if pd.isna(row.rsi_14) else float(row.rsi_14),
            "drawdown": None if pd.isna(row.drawdown) else float(row.drawdown),
        }
        for row in df.itertuples(index=False)
    ]

    # Fast batch update using a temporary staging table inside a single transaction
    with engine.begin() as conn:
        conn.exec_driver_sql("""
            CREATE TEMP TABLE tmp_metrics_backfill (
                stock_key INTEGER NOT NULL,
                date_key INTEGER NOT NULL,
                rsi_14 DOUBLE PRECISION,
                drawdown DOUBLE PRECISION
            ) ON COMMIT DROP
        """)
        insert_tmp = text("""
            INSERT INTO tmp_metrics_backfill (stock_key, date_key, rsi_14, drawdown)
            VALUES (:stock_key, :date_key, :rsi_14, :drawdown)
        """)
        for i in range(0, len(records), chunk_size):
            conn.execute(insert_tmp, records[i : i + chunk_size])

        conn.exec_driver_sql("""
            UPDATE marts.fact_daily_metrics AS fdm
            SET rsi_14 = tmp.rsi_14,
                drawdown = tmp.drawdown
            FROM tmp_metrics_backfill AS tmp
            WHERE fdm.stock_key = tmp.stock_key
              AND fdm.date_key = tmp.date_key
        """)

    return len(records)


def build_models(settings: Settings | None = None) -> dict[str, int]:
    """Run SQL staging + marts build and pandas RSI/drawdown backfill."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)
    engine = create_db_engine(cfg)

    sql_dir = PROJECT_ROOT / "sql"
    logger.info("Applying staging view (02_staging.sql)...")
    run_sql_file(engine, sql_dir / "02_staging.sql")

    logger.info("Ensuring star schema tables (03_marts_schema.sql)...")
    run_sql_file(engine, sql_dir / "03_marts_schema.sql")

    stock_count = upsert_dim_stock(engine)
    logger.info("Upserted %d rows into marts.dim_stock.", stock_count)

    logger.info("Loading dim_date, fact_daily_price, and SQL metrics (04_marts_load.sql)...")
    run_sql_file(engine, sql_dir / "04_marts_load.sql")

    updated_rows = backfill_rsi_and_drawdown(engine)
    logger.info("Backfilled pandas RSI(14) & drawdown for %d metric rows.", updated_rows)

    return {"stocks_upserted": stock_count, "metrics_backfilled": updated_rows}


if __name__ == "__main__":
    build_models()
