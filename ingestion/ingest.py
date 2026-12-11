"""Incremental OHLCV ingestion pipeline from yfinance into PostgreSQL raw.raw_prices."""

from __future__ import annotations

import logging
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pandas as pd
import yfinance as yf
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine
from sqlalchemy.schema import MetaData, Table

from ingestion.config import PROJECT_ROOT, STOCK_UNIVERSE, Settings, get_settings
from ingestion.db import create_db_engine, run_sql_file
from ingestion.dq import run_data_quality_checks

logger = logging.getLogger(__name__)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging with a consistent timestamped format."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )


def get_latest_dates_by_ticker(engine: Engine) -> dict[str, date]:
    """Return the latest stored trade_date for each ticker in raw.raw_prices."""
    query = text("""
        SELECT ticker, MAX(trade_date) AS max_date
        FROM raw.raw_prices
        GROUP BY ticker
    """)
    with engine.connect() as conn:
        rows = conn.execute(query).all()
    return {row[0]: row[1] for row in rows if row[1] is not None}


def compute_fetch_window(
    latest_date: date | None,
    history_years: int,
    today: date | None = None,
) -> tuple[date, date] | None:
    """Compute inclusive start and exclusive end dates for incremental yfinance download.

    Returns None when the ticker is already up to date through today.
    """
    ref_today = today or date.today()
    end_date = ref_today + timedelta(days=1)

    if latest_date is None:
        start_date = ref_today - timedelta(days=365 * history_years + 7)
        return start_date, end_date

    start_date = latest_date + timedelta(days=1)
    if start_date > ref_today:
        return None
    return start_date, end_date


def normalize_ohlcv_dataframe(df: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Normalize yfinance output (single or MultiIndex columns) into clean records."""
    if df is None or df.empty:
        return pd.DataFrame(
            columns=["ticker", "trade_date", "open", "high", "low", "close", "adj_close", "volume"]
        )

    cleaned = df.copy()
    if isinstance(cleaned.columns, pd.MultiIndex):
        if ticker in cleaned.columns.get_level_values(-1):
            cleaned = cleaned.xs(ticker, axis=1, level=-1)
        else:
            cleaned.columns = cleaned.columns.get_level_values(0)

    cleaned = cleaned.reset_index()
    col_map = {str(col).strip().lower().replace(" ", "_"): col for col in cleaned.columns}

    date_col = col_map.get("date") or col_map.get("datetime") or col_map.get("index")
    if date_col is None:
        raise ValueError(f"Could not find date column in yfinance output for {ticker}: {list(cleaned.columns)}")

    trade_dates = pd.to_datetime(cleaned[date_col]).dt.date

    def _col(name: str, fallback: str | None = None) -> pd.Series:
        key = col_map.get(name) or (col_map.get(fallback) if fallback else None)
        if key is None:
            return pd.Series([None] * len(cleaned), index=cleaned.index)
        return pd.to_numeric(cleaned[key], errors="coerce")

    out = pd.DataFrame(
        {
            "ticker": ticker,
            "trade_date": trade_dates,
            "open": _col("open"),
            "high": _col("high"),
            "low": _col("low"),
            "close": _col("close"),
            "adj_close": _col("adj_close", fallback="close"),
            "volume": _col("volume").fillna(0).astype("int64"),
        }
    )

    out = out.dropna(subset=["trade_date", "close"])
    out = out.drop_duplicates(subset=["ticker", "trade_date"], keep="last")
    return out.reset_index(drop=True)


def fetch_ticker_with_retry(
    ticker: str,
    start_date: date,
    end_date: date,
    max_retries: int,
    base_delay_seconds: float,
) -> pd.DataFrame:
    """Fetch OHLCV data for a single ticker with exponential backoff retries."""
    last_exc: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            raw_df = yf.download(
                tickers=ticker,
                start=start_date.isoformat(),
                end=end_date.isoformat(),
                interval="1d",
                auto_adjust=False,
                progress=False,
                threads=False,
            )
            return normalize_ohlcv_dataframe(raw_df, ticker)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt == max_retries:
                break
            sleep_for = base_delay_seconds * (2 ** (attempt - 1))
            logger.warning(
                "Attempt %d/%d failed for %s: %s. Retrying in %.1fs...",
                attempt,
                max_retries,
                ticker,
                exc,
                sleep_for,
            )
            time.sleep(sleep_for)

    raise RuntimeError(f"Exhausted {max_retries} retries fetching {ticker}") from last_exc


def upsert_raw_prices(engine: Engine, df: pd.DataFrame, chunk_size: int = 1000) -> int:
    """Upsert normalized OHLCV rows into raw.raw_prices on (ticker, trade_date)."""
    if df.empty:
        return 0

    metadata = MetaData(schema="raw")
    raw_prices = Table("raw_prices", metadata, autoload_with=engine)

    records: list[dict[str, Any]] = []
    for row in df.to_dict(orient="records"):
        records.append(
            {
                "ticker": row["ticker"],
                "trade_date": row["trade_date"],
                "open": None if pd.isna(row["open"]) else float(row["open"]),
                "high": None if pd.isna(row["high"]) else float(row["high"]),
                "low": None if pd.isna(row["low"]) else float(row["low"]),
                "close": None if pd.isna(row["close"]) else float(row["close"]),
                "adj_close": None if pd.isna(row["adj_close"]) else float(row["adj_close"]),
                "volume": int(row["volume"]),
            }
        )

    total_upserted = 0
    with engine.begin() as conn:
        for i in range(0, len(records), chunk_size):
            batch = records[i : i + chunk_size]
            stmt = pg_insert(raw_prices).values(batch)
            upsert_stmt = stmt.on_conflict_do_update(
                constraint="uq_raw_prices_ticker_date",
                set_={
                    "open": stmt.excluded.open,
                    "high": stmt.excluded.high,
                    "low": stmt.excluded.low,
                    "close": stmt.excluded.close,
                    "adj_close": stmt.excluded.adj_close,
                    "volume": stmt.excluded.volume,
                    "ingested_at": text("NOW()"),
                },
            )
            conn.execute(upsert_stmt)
            total_upserted += len(batch)

    return total_upserted


def _record_run_start(engine: Engine, run_id: UUID, tickers_attempted: int) -> None:
    sql = text("""
        INSERT INTO raw.ingestion_runs (run_id, started_at, status, tickers_attempted)
        VALUES (:run_id, :started_at, 'RUNNING', :tickers_attempted)
    """)
    with engine.begin() as conn:
        conn.execute(
            sql,
            {
                "run_id": str(run_id),
                "started_at": datetime.now(timezone.utc),
                "tickers_attempted": tickers_attempted,
            },
        )


def _record_run_finish(
    engine: Engine,
    run_id: UUID,
    status: str,
    succeeded: int,
    failed: int,
    rows_upserted: int,
    notes: str,
) -> None:
    sql = text("""
        UPDATE raw.ingestion_runs
        SET finished_at = :finished_at,
            status = :status,
            tickers_succeeded = :succeeded,
            tickers_failed = :failed,
            rows_upserted = :rows_upserted,
            notes = :notes
        WHERE run_id = :run_id
    """)
    with engine.begin() as conn:
        conn.execute(
            sql,
            {
                "run_id": str(run_id),
                "finished_at": datetime.now(timezone.utc),
                "status": status,
                "succeeded": succeeded,
                "failed": failed,
                "rows_upserted": rows_upserted,
                "notes": notes,
            },
        )


def run_ingestion(settings: Settings | None = None) -> dict[str, Any]:
    """Run incremental ingestion for all configured tickers followed by DQ checks."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    engine = create_db_engine(cfg, direct=True)
    raw_sql_path: Path = PROJECT_ROOT / "sql" / "01_raw.sql"
    run_sql_file(engine, raw_sql_path)

    run_id = uuid4()
    tickers = [stock.ticker for stock in STOCK_UNIVERSE]
    _record_run_start(engine, run_id, len(tickers))

    latest_dates = get_latest_dates_by_ticker(engine)
    succeeded = 0
    failed_tickers: list[str] = []
    total_rows = 0

    logger.info("Starting ingestion run %s for %d tickers", run_id, len(tickers))

    for stock in STOCK_UNIVERSE:
        ticker = stock.ticker
        latest = latest_dates.get(ticker)
        window = compute_fetch_window(latest, cfg.history_years)

        if window is None:
            logger.info("[%s] Already up to date (latest=%s). Skipping.", ticker, latest)
            succeeded += 1
            continue

        start_dt, end_dt = window
        try:
            df = fetch_ticker_with_retry(
                ticker=ticker,
                start_date=start_dt,
                end_date=end_dt,
                max_retries=cfg.ingest_max_retries,
                base_delay_seconds=cfg.ingest_retry_base_seconds,
            )
            if df.empty:
                logger.info("[%s] No new rows in window %s..%s.", ticker, start_dt, end_dt)
            else:
                upserted = upsert_raw_prices(engine, df)
                total_rows += upserted
                logger.info(
                    "[%s] Upserted %d rows (%s to %s).",
                    ticker,
                    upserted,
                    df["trade_date"].min(),
                    df["trade_date"].max(),
                )
            succeeded += 1
        except Exception as exc:  # noqa: BLE001
            logger.error("[%s] Failed ingestion: %s", ticker, exc)
            failed_tickers.append(ticker)

    dq_results = run_data_quality_checks(engine, run_id)
    has_dq_fail = any(r.status == "FAIL" for r in dq_results)

    if failed_tickers and succeeded == 0:
        run_status = "FAILED"
    elif failed_tickers or has_dq_fail:
        run_status = "PARTIAL"
    else:
        run_status = "SUCCESS"

    notes = (
        f"Failed tickers: {', '.join(failed_tickers)}"
        if failed_tickers
        else "All tickers processed cleanly."
    )
    _record_run_finish(
        engine=engine,
        run_id=run_id,
        status=run_status,
        succeeded=succeeded,
        failed=len(failed_tickers),
        rows_upserted=total_rows,
        notes=notes,
    )

    logger.info(
        "Finished run %s | status=%s | succeeded=%d | failed=%d | rows_upserted=%d",
        run_id,
        run_status,
        succeeded,
        len(failed_tickers),
        total_rows,
    )

    return {
        "run_id": str(run_id),
        "status": run_status,
        "succeeded": succeeded,
        "failed": len(failed_tickers),
        "failed_tickers": failed_tickers,
        "rows_upserted": total_rows,
        "dq_results": dq_results,
    }


if __name__ == "__main__":
    result = run_ingestion()
    has_dq_fail = any(r.status == "FAIL" for r in result["dq_results"])
    if result["status"] == "FAILED" or has_dq_fail:
        logger.error("Exiting with status 1 due to ingestion failure or DQ FAIL.")
        sys.exit(1)
