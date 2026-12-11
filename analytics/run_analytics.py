"""Compute Milestone 3 analytics marts: risk/return, beta, correlation, sector perf, and backtests."""

from __future__ import annotations

import logging
import sys
from datetime import timedelta

import pandas as pd
from psycopg2.extras import execute_values
from sqlalchemy import text
from sqlalchemy.engine import Engine

from analytics.backtest import run_golden_cross_backtest
from analytics.metrics import (
    compute_annualized_return,
    compute_annualized_volatility,
    compute_beta,
    compute_sharpe_ratio,
)
from ingestion.config import BENCHMARK_TICKER, PROJECT_ROOT, Settings, get_settings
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


def _trailing_return(df: pd.DataFrame, months: int | None = None, years: int | None = None) -> float | None:
    """Compute trailing total return from close price at or just before target lookback date."""
    if df.empty or len(df) < 2:
        return None
    latest_date = df["trade_date"].iloc[-1]
    latest_close = float(df["close"].iloc[-1])
    days_back = (years * 365) if years else (months * 30 if months else 0)
    target_date = latest_date - timedelta(days=days_back)

    eligible = df[df["trade_date"] <= target_date]
    if eligible.empty:
        base_close = float(df["close"].iloc[0])
    else:
        base_close = float(eligible["close"].iloc[-1])

    if base_close <= 0.0:
        return None
    return float((latest_close / base_close) - 1.0)


def load_joined_marts_frame(engine: Engine) -> pd.DataFrame:
    """Fetch price + daily metric time series joined with stock and date dimensions."""
    query = """
        SELECT
            ds.stock_key,
            ds.ticker,
            ds.company_name,
            ds.sector,
            ds.industry,
            ds.is_benchmark,
            dd.date AS trade_date,
            fp.close,
            fp.volume,
            fm.daily_return,
            fm.sma_20,
            fm.sma_50,
            fm.sma_200,
            fm.rsi_14,
            fm.volatility_30d,
            fm.drawdown
        FROM marts.fact_daily_price fp
        JOIN marts.dim_stock ds ON ds.stock_key = fp.stock_key
        JOIN marts.dim_date dd ON dd.date_key = fp.date_key
        LEFT JOIN marts.fact_daily_metrics fm
            ON fm.stock_key = fp.stock_key AND fm.date_key = fp.date_key
        ORDER BY ds.ticker, dd.date
    """
    df = pd.read_sql(query, engine)
    df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
    return df


def compute_and_store_analytics(engine: Engine, risk_free_rate: float) -> dict[str, int]:
    """Compute all Milestone 3 analytics tables and persist them into PostgreSQL marts."""
    df = load_joined_marts_frame(engine)
    if df.empty:
        raise RuntimeError("No data in star schema marts. Run ingestion and build_models first.")

    bench_df = df[df["ticker"] == BENCHMARK_TICKER].set_index("trade_date")
    bench_returns = bench_df["daily_return"] if not bench_df.empty else pd.Series(dtype="float64")

    summary_rows: list[dict[str, object]] = []
    signal_rows: list[dict[str, object]] = []
    bt_summary_rows: list[dict[str, object]] = []
    bt_curve_frames: list[pd.DataFrame] = []

    for ticker, grp in df.groupby("ticker", sort=False):
        grp = grp.sort_values("trade_date").reset_index(drop=True)
        meta = grp.iloc[-1]

        latest_date = meta["trade_date"]
        latest_close = float(meta["close"])
        daily_chg = None if pd.isna(meta["daily_return"]) else float(meta["daily_return"])

        ann_ret = compute_annualized_return(grp["daily_return"])
        ann_vol = compute_annualized_volatility(grp["daily_return"])
        sharpe = compute_sharpe_ratio(ann_ret, ann_vol, risk_free_rate=risk_free_rate)
        max_dd = float(grp["drawdown"].min()) if grp["drawdown"].notna().any() else 0.0

        if bool(meta["is_benchmark"]):
            beta = 1.0
        else:
            stock_rets = grp.set_index("trade_date")["daily_return"]
            beta = compute_beta(stock_rets, bench_returns)

        cutoff_52w = latest_date - timedelta(days=365)
        recent_52w = grp[grp["trade_date"] >= cutoff_52w]
        high_52w = float(recent_52w["close"].max()) if not recent_52w.empty else latest_close
        low_52w = float(recent_52w["close"].min()) if not recent_52w.empty else latest_close
        avg_vol_30d = float(grp["volume"].tail(30).mean())

        summary_rows.append(
            {
                "stock_key": int(meta["stock_key"]),
                "ticker": ticker,
                "company_name": meta["company_name"],
                "sector": meta["sector"],
                "is_benchmark": bool(meta["is_benchmark"]),
                "latest_date": latest_date,
                "latest_close": latest_close,
                "daily_change_pct": daily_chg,
                "return_1m": _trailing_return(grp, months=1),
                "return_6m": _trailing_return(grp, months=6),
                "return_1y": _trailing_return(grp, years=1),
                "return_5y": _trailing_return(grp, years=5),
                "annualized_return": ann_ret,
                "annualized_volatility": ann_vol,
                "sharpe_ratio": sharpe,
                "max_drawdown": max_dd,
                "beta_vs_nifty": beta,
                "high_52w": high_52w,
                "low_52w": low_52w,
                "avg_volume_30d": avg_vol_30d,
                "risk_free_rate": risk_free_rate,
            }
        )

        # Golden Cross / Death Cross backtest
        curve_df, bt_summary = run_golden_cross_backtest(grp, ticker, risk_free_rate=risk_free_rate)
        if bt_summary is not None and not curve_df.empty:
            bt_summary_rows.append(
                {
                    "ticker": bt_summary.ticker,
                    "start_date": bt_summary.start_date,
                    "end_date": bt_summary.end_date,
                    "total_trades": bt_summary.total_trades,
                    "strategy_total_return": bt_summary.strategy_total_return,
                    "buy_hold_total_return": bt_summary.buy_hold_total_return,
                    "strategy_cagr": bt_summary.strategy_cagr,
                    "buy_hold_cagr": bt_summary.buy_hold_cagr,
                    "strategy_max_drawdown": bt_summary.strategy_max_drawdown,
                    "buy_hold_max_drawdown": bt_summary.buy_hold_max_drawdown,
                    "strategy_sharpe": bt_summary.strategy_sharpe,
                    "buy_hold_sharpe": bt_summary.buy_hold_sharpe,
                    "pct_time_in_market": bt_summary.pct_time_in_market,
                }
            )
            bt_curve_frames.append(curve_df)

            events = curve_df[curve_df["signal_event"].notna()]
            for ev in events.itertuples(index=False):
                signal_rows.append(
                    {
                        "stock_key": int(meta["stock_key"]),
                        "ticker": ticker,
                        "signal_date": ev.trade_date,
                        "signal_type": ev.signal_event,
                        "close_price": float(ev.close),
                        "sma_50": float(ev.sma_50),
                        "sma_200": float(ev.sma_200),
                    }
                )

    summary_df = pd.DataFrame(summary_rows)

    # Sector performance rollup (exclude market benchmark index)
    equities = summary_df[~summary_df["is_benchmark"]].copy()
    sector_df = (
        equities.groupby("sector", as_index=False)
        .agg(
            stock_count=("ticker", "count"),
            avg_daily_change_pct=("daily_change_pct", "mean"),
            avg_return_1m=("return_1m", "mean"),
            avg_return_6m=("return_6m", "mean"),
            avg_return_1y=("return_1y", "mean"),
            avg_return_5y=("return_5y", "mean"),
            avg_annualized_return=("annualized_return", "mean"),
            avg_annualized_volatility=("annualized_volatility", "mean"),
            avg_sharpe_ratio=("sharpe_ratio", "mean"),
            avg_max_drawdown=("max_drawdown", "mean"),
        )
    )

    # Pairwise return correlation matrix
    pivoted = df.pivot(index="trade_date", columns="ticker", values="daily_return")
    corr_matrix = pivoted.corr()
    obs_matrix = pivoted.notna().astype(int).T @ pivoted.notna().astype(int)

    corr_rows: list[dict[str, object]] = []
    tickers_list = list(corr_matrix.columns)
    for ta in tickers_list:
        for tb in tickers_list:
            val = corr_matrix.loc[ta, tb]
            if pd.notna(val):
                corr_rows.append(
                    {
                        "ticker_a": ta,
                        "ticker_b": tb,
                        "correlation": float(val),
                        "observations": int(obs_matrix.loc[ta, tb]),
                    }
                )

    all_curves_df = pd.concat(bt_curve_frames, ignore_index=True) if bt_curve_frames else pd.DataFrame()

    # Persist atomically inside a single transaction
    with engine.begin() as conn:
        conn.exec_driver_sql("TRUNCATE TABLE marts.stock_performance_summary")
        conn.exec_driver_sql("TRUNCATE TABLE marts.stock_correlation_matrix")
        conn.exec_driver_sql("TRUNCATE TABLE marts.sector_performance")
        conn.exec_driver_sql("TRUNCATE TABLE marts.golden_cross_signals RESTART IDENTITY")
        conn.exec_driver_sql("TRUNCATE TABLE marts.golden_cross_backtest_summary")
        conn.exec_driver_sql("TRUNCATE TABLE marts.golden_cross_equity_curve")

        conn.execute(
            text("""
                INSERT INTO marts.stock_performance_summary (
                    stock_key, ticker, company_name, sector, is_benchmark,
                    latest_date, latest_close, daily_change_pct,
                    return_1m, return_6m, return_1y, return_5y,
                    annualized_return, annualized_volatility, sharpe_ratio,
                    max_drawdown, beta_vs_nifty, high_52w, low_52w, avg_volume_30d,
                    risk_free_rate
                ) VALUES (
                    :stock_key, :ticker, :company_name, :sector, :is_benchmark,
                    :latest_date, :latest_close, :daily_change_pct,
                    :return_1m, :return_6m, :return_1y, :return_5y,
                    :annualized_return, :annualized_volatility, :sharpe_ratio,
                    :max_drawdown, :beta_vs_nifty, :high_52w, :low_52w, :avg_volume_30d,
                    :risk_free_rate
                )
            """),
            summary_rows,
        )

        if corr_rows:
            corr_tuples = [
                (r["ticker_a"], r["ticker_b"], r["correlation"], r["observations"])
                for r in corr_rows
            ]
            raw_cur = conn.connection.cursor()
            execute_values(
                raw_cur,
                "INSERT INTO marts.stock_correlation_matrix (ticker_a, ticker_b, correlation, observations) VALUES %s",
                corr_tuples,
                page_size=1000,
            )
            raw_cur.close()

        if not sector_df.empty:
            conn.execute(
                text("""
                    INSERT INTO marts.sector_performance (
                        sector, stock_count, avg_daily_change_pct,
                        avg_return_1m, avg_return_6m, avg_return_1y, avg_return_5y,
                        avg_annualized_return, avg_annualized_volatility,
                        avg_sharpe_ratio, avg_max_drawdown
                    ) VALUES (
                        :sector, :stock_count, :avg_daily_change_pct,
                        :avg_return_1m, :avg_return_6m, :avg_return_1y, :avg_return_5y,
                        :avg_annualized_return, :avg_annualized_volatility,
                        :avg_sharpe_ratio, :avg_max_drawdown
                    )
                """),
                sector_df.to_dict(orient="records"),
            )

        if signal_rows:
            conn.execute(
                text("""
                    INSERT INTO marts.golden_cross_signals (
                        stock_key, ticker, signal_date, signal_type, close_price, sma_50, sma_200
                    ) VALUES (
                        :stock_key, :ticker, :signal_date, :signal_type, :close_price, :sma_50, :sma_200
                    )
                """),
                signal_rows,
            )

        if bt_summary_rows:
            conn.execute(
                text("""
                    INSERT INTO marts.golden_cross_backtest_summary (
                        ticker, start_date, end_date, total_trades,
                        strategy_total_return, buy_hold_total_return,
                        strategy_cagr, buy_hold_cagr,
                        strategy_max_drawdown, buy_hold_max_drawdown,
                        strategy_sharpe, buy_hold_sharpe, pct_time_in_market
                    ) VALUES (
                        :ticker, :start_date, :end_date, :total_trades,
                        :strategy_total_return, :buy_hold_total_return,
                        :strategy_cagr, :buy_hold_cagr,
                        :strategy_max_drawdown, :buy_hold_max_drawdown,
                        :strategy_sharpe, :buy_hold_sharpe, :pct_time_in_market
                    )
                """),
                bt_summary_rows,
            )

        if not all_curves_df.empty:
            curve_tuples = [
                (
                    row.ticker,
                    row.trade_date,
                    float(row.close),
                    None if pd.isna(row.sma_50) else float(row.sma_50),
                    None if pd.isna(row.sma_200) else float(row.sma_200),
                    int(row.position),
                    None if pd.isna(row.signal_event) else str(row.signal_event),
                    float(row.strategy_equity),
                    float(row.buy_hold_equity),
                )
                for row in all_curves_df.itertuples(index=False)
            ]
            raw_cur = conn.connection.cursor()
            execute_values(
                raw_cur,
                """
                INSERT INTO marts.golden_cross_equity_curve (
                    ticker, trade_date, close, sma_50, sma_200,
                    position, signal_event, strategy_equity, buy_hold_equity
                ) VALUES %s
                """,
                curve_tuples,
                page_size=3000,
            )
            raw_cur.close()

    return {
        "stocks_summarized": len(summary_rows),
        "sectors": len(sector_df),
        "correlation_pairs": len(corr_rows),
        "signals": len(signal_rows),
        "backtest_rows": len(all_curves_df),
    }


def run_analytics(settings: Settings | None = None) -> dict[str, int]:
    """Ensure analytics mart tables exist and compute all Milestone 3 analytics."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)
    engine = create_db_engine(cfg, direct=True)

    sql_path = PROJECT_ROOT / "sql" / "05_analytics_marts.sql"
    run_sql_file(engine, sql_path)
    counts = compute_and_store_analytics(engine, risk_free_rate=cfg.risk_free_rate)
    logger.info("Analytics marts updated: %s", counts)
    return counts


if __name__ == "__main__":
    run_analytics()
