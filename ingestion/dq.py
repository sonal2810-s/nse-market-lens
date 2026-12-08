"""Data quality checks logged to raw.dq_log."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DQCheckResult:
    """Result of a single data quality check."""

    check_name: str
    status: str  # PASS, FAIL, WARN
    failed_rows: int
    ticker: str | None
    details: str


def check_no_null_closes(engine: Engine) -> DQCheckResult:
    """Ensure no rows in raw.raw_prices have NULL close prices."""
    query = text("""
        SELECT COUNT(*) AS cnt,
               STRING_AGG(DISTINCT ticker, ', ') AS affected_tickers
        FROM raw.raw_prices
        WHERE close IS NULL
    """)
    with engine.connect() as conn:
        row = conn.execute(query).mappings().one()
    cnt = int(row["cnt"] or 0)
    affected = row["affected_tickers"] or ""
    status = "PASS" if cnt == 0 else "FAIL"
    details = "All rows have non-null close prices." if cnt == 0 else f"Null close in tickers: {affected}"
    return DQCheckResult("no_null_closes", status, cnt, "ALL", details)


def check_no_negative_volume(engine: Engine) -> DQCheckResult:
    """Ensure no rows in raw.raw_prices have negative trading volume."""
    query = text("""
        SELECT COUNT(*) AS cnt,
               STRING_AGG(DISTINCT ticker, ', ') AS affected_tickers
        FROM raw.raw_prices
        WHERE volume < 0
    """)
    with engine.connect() as conn:
        row = conn.execute(query).mappings().one()
    cnt = int(row["cnt"] or 0)
    affected = row["affected_tickers"] or ""
    status = "PASS" if cnt == 0 else "FAIL"
    details = "No negative volume rows found." if cnt == 0 else f"Negative volume in tickers: {affected}"
    return DQCheckResult("no_negative_volume", status, cnt, "ALL", details)


def check_no_duplicate_ticker_date(engine: Engine) -> DQCheckResult:
    """Verify uniqueness of (ticker, trade_date) across raw.raw_prices."""
    query = text("""
        SELECT COUNT(*) AS dup_groups
        FROM (
            SELECT ticker, trade_date
            FROM raw.raw_prices
            GROUP BY ticker, trade_date
            HAVING COUNT(*) > 1
        ) dups
    """)
    with engine.connect() as conn:
        cnt = int(conn.execute(query).scalar() or 0)
    status = "PASS" if cnt == 0 else "FAIL"
    details = (
        "No duplicate (ticker, trade_date) rows."
        if cnt == 0
        else f"Found {cnt} duplicate (ticker, trade_date) groups."
    )
    return DQCheckResult("no_duplicate_ticker_date", status, cnt, "ALL", details)


def check_large_single_day_moves(engine: Engine, threshold: float = 0.20) -> DQCheckResult:
    """Flag single-day price moves exceeding threshold (default 20%)."""
    query = text("""
        WITH ordered AS (
            SELECT
                ticker,
                trade_date,
                close,
                LAG(close) OVER (PARTITION BY ticker ORDER BY trade_date) AS prev_close
            FROM raw.raw_prices
            WHERE close IS NOT NULL AND close > 0
        ),
        moves AS (
            SELECT
                ticker,
                trade_date,
                ((close - prev_close) / prev_close) AS pct_change
            FROM ordered
            WHERE prev_close IS NOT NULL AND prev_close > 0
        )
        SELECT
            ticker,
            trade_date,
            ROUND((pct_change * 100)::numeric, 2) AS pct_move
        FROM moves
        WHERE ABS(pct_change) > :threshold
        ORDER BY ABS(pct_change) DESC, trade_date DESC
    """)
    with engine.connect() as conn:
        rows = conn.execute(query, {"threshold": threshold}).mappings().all()

    cnt = len(rows)
    if cnt == 0:
        return DQCheckResult(
            "single_day_move_gt_20pct",
            "PASS",
            0,
            "ALL",
            "No single-day moves above 20% detected.",
        )

    samples = "; ".join(
        f"{r['ticker']} on {r['trade_date']} ({r['pct_move']:+}%)" for r in rows[:10]
    )
    suffix = f" (+{cnt - 10} more)" if cnt > 10 else ""
    return DQCheckResult(
        "single_day_move_gt_20pct",
        "WARN",
        cnt,
        "ALL",
        f"Flagged {cnt} single-day move(s) > {int(threshold * 100)}%: {samples}{suffix}",
    )


def persist_dq_results(engine: Engine, run_id: UUID, results: Sequence[DQCheckResult]) -> None:
    """Insert DQ check results into raw.dq_log."""
    insert_sql = text("""
        INSERT INTO raw.dq_log (run_id, ticker, check_name, status, failed_rows, details)
        VALUES (:run_id, :ticker, :check_name, :status, :failed_rows, :details)
    """)
    payload = [
        {
            "run_id": str(run_id),
            "ticker": res.ticker,
            "check_name": res.check_name,
            "status": res.status,
            "failed_rows": res.failed_rows,
            "details": res.details,
        }
        for res in results
    ]
    with engine.begin() as conn:
        conn.execute(insert_sql, payload)


def run_data_quality_checks(engine: Engine, run_id: UUID) -> list[DQCheckResult]:
    """Execute all raw-layer data quality checks and persist them to raw.dq_log."""
    results = [
        check_no_null_closes(engine),
        check_no_negative_volume(engine),
        check_no_duplicate_ticker_date(engine),
        check_large_single_day_moves(engine, threshold=0.20),
    ]
    persist_dq_results(engine, run_id, results)
    for res in results:
        log_fn = logger.warning if res.status in {"FAIL", "WARN"} else logger.info
        log_fn("DQ [%s] %s (rows=%d): %s", res.status, res.check_name, res.failed_rows, res.details)
    return results
