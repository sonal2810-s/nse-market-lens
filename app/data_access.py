"""Cached PostgreSQL read layer for the NSE Market Lens Streamlit frontend."""

from __future__ import annotations

import logging
from functools import lru_cache

import pandas as pd
import streamlit as st
from sqlalchemy import text
from sqlalchemy.engine import Engine

from ingestion.config import get_settings
from ingestion.db import create_db_engine

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return a cached SQLAlchemy engine."""
    return create_db_engine(get_settings())


@st.cache_data(ttl=300, show_spinner=False)
def check_database_health() -> tuple[bool, str]:
    """Check whether PostgreSQL and marts tables are reachable."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            count = conn.execute(text("SELECT COUNT(*) FROM marts.stock_performance_summary")).scalar()
        if not count:
            return False, "Analytics marts are empty. Run `python -m analytics.run_analytics`."
        return True, "Connected"
    except Exception as exc:  # noqa: BLE001
        logger.error("Database connectivity error: %s", exc)
        return False, f"Database unavailable: {exc}"


@st.cache_data(ttl=300, show_spinner=False)
def load_performance_summary() -> pd.DataFrame:
    """Load stock-level summary metrics from marts.stock_performance_summary."""
    query = """
        SELECT
            stock_key, ticker, company_name, sector, is_benchmark,
            latest_date, latest_close, daily_change_pct,
            return_1m, return_6m, return_1y, return_5y,
            annualized_return, annualized_volatility, sharpe_ratio,
            max_drawdown, beta_vs_nifty, high_52w, low_52w,
            avg_volume_30d, risk_free_rate, computed_at
        FROM marts.stock_performance_summary
        ORDER BY is_benchmark DESC, ticker ASC
    """
    df = pd.read_sql(query, get_engine())
    if not df.empty:
        df["latest_date"] = pd.to_datetime(df["latest_date"])
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_sector_performance() -> pd.DataFrame:
    """Load sector-level summary metrics from marts.sector_performance."""
    query = """
        SELECT
            sector, stock_count, avg_daily_change_pct,
            avg_return_1m, avg_return_6m, avg_return_1y, avg_return_5y,
            avg_annualized_return, avg_annualized_volatility,
            avg_sharpe_ratio, avg_max_drawdown
        FROM marts.sector_performance
        ORDER BY avg_return_1y DESC NULLS LAST
    """
    return pd.read_sql(query, get_engine())


@st.cache_data(ttl=300, show_spinner=False)
def load_price_and_metrics(ticker: str) -> pd.DataFrame:
    """Load full daily OHLCV and technical indicator series for a single ticker."""
    query = text("""
        SELECT
            dd.date AS trade_date,
            fp.open,
            fp.high,
            fp.low,
            fp.close,
            fp.adj_close,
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
        WHERE ds.ticker = :ticker
        ORDER BY dd.date ASC
    """)
    with get_engine().connect() as conn:
        df = pd.read_sql(query, conn, params={"ticker": ticker})
    if not df.empty:
        df["trade_date"] = pd.to_datetime(df["trade_date"])
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_multi_stock_series(tickers: tuple[str, ...]) -> pd.DataFrame:
    """Load close price, daily return, and drawdown for a tuple of tickers."""
    if not tickers:
        return pd.DataFrame()
    query = text("""
        SELECT
            ds.ticker,
            ds.company_name,
            ds.sector,
            dd.date AS trade_date,
            fp.close,
            fm.daily_return,
            fm.drawdown
        FROM marts.fact_daily_price fp
        JOIN marts.dim_stock ds ON ds.stock_key = fp.stock_key
        JOIN marts.dim_date dd ON dd.date_key = fp.date_key
        LEFT JOIN marts.fact_daily_metrics fm
            ON fm.stock_key = fp.stock_key AND fm.date_key = fp.date_key
        WHERE ds.ticker = ANY(:tickers)
        ORDER BY dd.date ASC, ds.ticker ASC
    """)
    with get_engine().connect() as conn:
        df = pd.read_sql(query, conn, params={"tickers": list(tickers)})
    if not df.empty:
        df["trade_date"] = pd.to_datetime(df["trade_date"])
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_correlation_matrix() -> pd.DataFrame:
    """Load pairwise stock return correlation matrix as a pivoted square DataFrame."""
    query = """
        SELECT ticker_a, ticker_b, correlation
        FROM marts.stock_correlation_matrix
        ORDER BY ticker_a, ticker_b
    """
    raw = pd.read_sql(query, get_engine())
    if raw.empty:
        return pd.DataFrame()
    return raw.pivot(index="ticker_a", columns="ticker_b", values="correlation")


@st.cache_data(ttl=300, show_spinner=False)
def load_backtest_summaries() -> pd.DataFrame:
    """Load Golden Cross backtest summary metrics for all tickers."""
    query = """
        SELECT
            b.ticker,
            ds.company_name,
            ds.sector,
            b.start_date,
            b.end_date,
            b.total_trades,
            b.strategy_total_return,
            b.buy_hold_total_return,
            b.strategy_cagr,
            b.buy_hold_cagr,
            b.strategy_max_drawdown,
            b.buy_hold_max_drawdown,
            b.strategy_sharpe,
            b.buy_hold_sharpe,
            b.pct_time_in_market
        FROM marts.golden_cross_backtest_summary b
        JOIN marts.dim_stock ds ON ds.ticker = b.ticker
        ORDER BY b.ticker
    """
    return pd.read_sql(query, get_engine())


@st.cache_data(ttl=300, show_spinner=False)
def load_backtest_curve(ticker: str) -> pd.DataFrame:
    """Load daily Golden Cross equity curve and signals for a single ticker."""
    query = text("""
        SELECT
            trade_date,
            close,
            sma_50,
            sma_200,
            position,
            signal_event,
            strategy_equity,
            buy_hold_equity
        FROM marts.golden_cross_equity_curve
        WHERE ticker = :ticker
        ORDER BY trade_date ASC
    """)
    with get_engine().connect() as conn:
        df = pd.read_sql(query, conn, params={"ticker": ticker})
    if not df.empty:
        df["trade_date"] = pd.to_datetime(df["trade_date"])
    return df


@st.cache_data(ttl=120, show_spinner=False)
def load_data_health() -> dict[str, pd.DataFrame]:
    """Load ingestion run history, DQ logs, and raw table coverage stats."""
    engine = get_engine()
    runs_df = pd.read_sql(
        """
        SELECT run_id::text, started_at, finished_at, status,
               tickers_attempted, tickers_succeeded, tickers_failed,
               rows_upserted, notes
        FROM raw.ingestion_runs
        ORDER BY started_at DESC
        LIMIT 20
        """,
        engine,
    )
    dq_df = pd.read_sql(
        """
        SELECT id, run_id::text, run_timestamp, ticker, check_name,
               status, failed_rows, details
        FROM raw.dq_log
        ORDER BY run_timestamp DESC, id DESC
        LIMIT 50
        """,
        engine,
    )
    coverage_df = pd.read_sql(
        """
        SELECT
            COUNT(*) AS total_price_rows,
            COUNT(DISTINCT ticker) AS total_tickers,
            MIN(trade_date) AS earliest_date,
            MAX(trade_date) AS latest_date
        FROM raw.raw_prices
        """,
        engine,
    )
    return {"runs": runs_df, "dq_log": dq_df, "coverage": coverage_df}
