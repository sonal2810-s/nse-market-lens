"""Independent validation checks for NSE Market Lens marts against raw/price data."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analytics.metrics import (
    compute_annualized_return,
    compute_annualized_volatility,
    compute_beta,
    compute_daily_returns,
    compute_drawdown,
    compute_sharpe_ratio,
)
from ingestion.config import BENCHMARK_TICKER, get_settings, redact_database_url
from ingestion.db import create_db_engine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Fill in reference close prices from NSE/Yahoo Finance for manual spot-checking.
# Leave as None for tickers you haven't filled in yet; any non-None value is verified within tolerance.
REFERENCE_CLOSES: dict[str, float | None] = {
    "^NSEI": None,
    "RELIANCE.NS": None,
    "TCS.NS": None,
    "HDFCBANK.NS": None,
    "INFY.NS": None,
}


@dataclass(frozen=True)
class MetricDiscrepancy:
    """Single metric mismatch between independent pandas recomputation and DB mart."""

    ticker: str
    metric: str
    expected: float | None
    actual: float | None
    diff: float | None


def check_row_count_gaps(engine: Engine, max_missing_vs_benchmark: int = 10) -> list[str]:
    """Verify raw->marts parity and check for unexpected trading-day gaps vs ^NSEI."""
    issues: list[str] = []
    with engine.connect() as conn:
        raw_cnt = int(conn.execute(text("SELECT COUNT(*) FROM raw.raw_prices")).scalar() or 0)
        price_cnt = int(conn.execute(text("SELECT COUNT(*) FROM marts.fact_daily_price")).scalar() or 0)
        metric_cnt = int(conn.execute(text("SELECT COUNT(*) FROM marts.fact_daily_metrics")).scalar() or 0)

        if raw_cnt == 0:
            issues.append("raw.raw_prices is empty.")
            return issues
        if raw_cnt != price_cnt:
            issues.append(f"Row-count mismatch: raw.raw_prices={raw_cnt} vs marts.fact_daily_price={price_cnt}")
        if price_cnt != metric_cnt:
            issues.append(f"Row-count mismatch: marts.fact_daily_price={price_cnt} vs marts.fact_daily_metrics={metric_cnt}")

        per_ticker = conn.execute(
            text("""
                SELECT ds.ticker, COUNT(*) AS rows, MIN(dd.date) AS min_dt, MAX(dd.date) AS max_dt
                FROM marts.fact_daily_price fp
                JOIN marts.dim_stock ds ON ds.stock_key = fp.stock_key
                JOIN marts.dim_date dd ON dd.date_key = fp.date_key
                GROUP BY ds.ticker
                ORDER BY ds.ticker
            """)
        ).mappings().all()

    counts_map = {r["ticker"]: int(r["rows"]) for r in per_ticker}
    bench_rows = counts_map.get(BENCHMARK_TICKER, 0)
    if bench_rows == 0:
        issues.append(f"Benchmark {BENCHMARK_TICKER} has 0 rows in marts.fact_daily_price.")
    else:
        for ticker, cnt in counts_map.items():
            gap = bench_rows - cnt
            if gap > max_missing_vs_benchmark:
                issues.append(
                    f"Ticker {ticker} has {cnt} rows vs {bench_rows} for {BENCHMARK_TICKER} (gap={gap} > {max_missing_vs_benchmark})."
                )

    return issues


def check_reference_closes(
    summary_df: pd.DataFrame,
    references: dict[str, float | None],
    rel_tol: float = 0.005,
) -> tuple[list[str], int]:
    """Compare latest stored close prices against user-supplied reference values."""
    issues: list[str] = []
    checked = 0
    lookup = summary_df.set_index("ticker")["latest_close"].to_dict()

    for ticker, ref_val in references.items():
        if ref_val is None:
            continue
        checked += 1
        actual = lookup.get(ticker)
        if actual is None:
            issues.append(f"Reference ticker {ticker} missing from marts.stock_performance_summary.")
            continue
        rel_diff = abs(float(actual) - float(ref_val)) / max(abs(float(ref_val)), 1e-9)
        if rel_diff > rel_tol:
            issues.append(
                f"Spot-check mismatch for {ticker}: stored={actual:.2f}, ref={ref_val:.2f} (rel_diff={rel_diff:.4%})."
            )
    return issues, checked


def recompute_and_compare_metrics(
    prices_df: pd.DataFrame,
    summary_df: pd.DataFrame,
    risk_free_rate: float,
    atol: float = 1e-5,
) -> list[MetricDiscrepancy]:
    """Independently recompute return, vol, Sharpe, max drawdown, and beta in pandas and compare."""
    discrepancies: list[MetricDiscrepancy] = []

    bench_df = prices_df[prices_df["ticker"] == BENCHMARK_TICKER].sort_values("trade_date")
    bench_ret = compute_daily_returns(bench_df.set_index("trade_date")["close"])

    summary_map = summary_df.set_index("ticker").to_dict(orient="index")

    for ticker, grp in prices_df.groupby("ticker", sort=False):
        grp = grp.sort_values("trade_date").reset_index(drop=True)
        rets = compute_daily_returns(grp["close"])
        dd = compute_drawdown(grp["close"])

        expected_ret = compute_annualized_return(rets)
        expected_vol = compute_annualized_volatility(rets)
        expected_sharpe = compute_sharpe_ratio(expected_ret, expected_vol, risk_free_rate=risk_free_rate)
        expected_dd = float(dd.min()) if dd.notna().any() else 0.0

        if ticker == BENCHMARK_TICKER:
            expected_beta: float | None = 1.0
        else:
            stock_ret_idx = pd.Series(rets.values, index=grp["trade_date"])
            expected_beta = compute_beta(stock_ret_idx, bench_ret)

        stored = summary_map.get(ticker)
        if stored is None:
            discrepancies.append(MetricDiscrepancy(ticker, "missing_row", None, None, None))
            continue

        pairs = [
            ("annualized_return", expected_ret, stored.get("annualized_return")),
            ("annualized_volatility", expected_vol, stored.get("annualized_volatility")),
            ("sharpe_ratio", expected_sharpe, stored.get("sharpe_ratio")),
            ("max_drawdown", expected_dd, stored.get("max_drawdown")),
            ("beta_vs_nifty", expected_beta, stored.get("beta_vs_nifty")),
        ]
        for metric_name, exp_val, act_val in pairs:
            if exp_val is None and (act_val is None or pd.isna(act_val)):
                continue
            if exp_val is None or act_val is None or pd.isna(act_val):
                discrepancies.append(MetricDiscrepancy(ticker, metric_name, exp_val, act_val, None))
                continue
            diff = abs(float(exp_val) - float(act_val))
            if diff > atol or np.isnan(diff):
                discrepancies.append(
                    MetricDiscrepancy(ticker, metric_name, float(exp_val), float(act_val), float(diff))
                )

    return discrepancies


def run_validation(ref_file: Path | None = None) -> bool:
    """Execute all validation checks against the configured database."""
    cfg = get_settings()
    logger.info("Validating marts on %s (RISK_FREE_RATE=%.4f)", redact_database_url(cfg.direct_database_url), cfg.risk_free_rate)
    engine = create_db_engine(cfg, direct=True)

    gap_issues = check_row_count_gaps(engine)
    if gap_issues:
        for issue in gap_issues:
            logger.error("[GAP FAIL] %s", issue)
    else:
        logger.info("[PASS] Row-count parity and trading-day coverage checks passed.")

    summary_df = pd.read_sql("SELECT * FROM marts.stock_performance_summary", engine)
    prices_df = pd.read_sql(
        """
        SELECT ds.ticker, dd.date AS trade_date, fp.close
        FROM marts.fact_daily_price fp
        JOIN marts.dim_stock ds ON ds.stock_key = fp.stock_key
        JOIN marts.dim_date dd ON dd.date_key = fp.date_key
        ORDER BY ds.ticker, dd.date
        """,
        engine,
    )

    refs = dict(REFERENCE_CLOSES)
    if ref_file is not None and ref_file.exists():
        refs.update(json.loads(ref_file.read_text(encoding="utf-8")))

    ref_issues, checked_refs = check_reference_closes(summary_df, refs)
    if ref_issues:
        for issue in ref_issues:
            logger.error("[SPOT-CHECK FAIL] %s", issue)
    elif checked_refs == 0:
        logger.info("[SKIP] No non-null REFERENCE_CLOSES provided; spot-check ready for user reference values.")
    else:
        logger.info("[PASS] Spot-checked %d reference close price(s).", checked_refs)

    discrepancies = recompute_and_compare_metrics(
        prices_df=prices_df,
        summary_df=summary_df,
        risk_free_rate=cfg.risk_free_rate,
    )
    if discrepancies:
        for d in discrepancies[:15]:
            logger.error("[METRIC MISMATCH] %s", asdict(d))
    else:
        logger.info(
            "[PASS] Independent pandas recomputation matched marts.stock_performance_summary across all %d tickers (atol=1e-5).",
            len(summary_df),
        )

    return not gap_issues and not ref_issues and not discrepancies


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate NSE Market Lens marts.")
    parser.add_argument("--ref-file", type=Path, default=None, help="Optional JSON mapping ticker -> reference close.")
    args = parser.parse_args()
    ok = run_validation(ref_file=args.ref_file)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
