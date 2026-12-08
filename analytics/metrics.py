"""Reusable financial metric calculations in pandas and NumPy."""

from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def compute_daily_returns(close: pd.Series) -> pd.Series:
    """Compute simple daily percentage returns from a close price series."""
    if close.empty:
        return pd.Series(dtype="float64", index=close.index)
    series = pd.to_numeric(close, errors="coerce")
    return series.pct_change()


def compute_drawdown(close: pd.Series) -> pd.Series:
    """Compute rolling peak-to-trough drawdown (<= 0.0) from a close price series."""
    if close.empty:
        return pd.Series(dtype="float64", index=close.index)
    series = pd.to_numeric(close, errors="coerce")
    running_max = series.cummax()
    drawdown = (series / running_max) - 1.0
    return drawdown.where(running_max > 0)


def compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Compute Wilder's Relative Strength Index (RSI) over the given lookback period."""
    if period <= 0:
        raise ValueError("RSI period must be positive.")
    if close.empty:
        return pd.Series(dtype="float64", index=close.index)

    series = pd.to_numeric(close, errors="coerce")
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)

    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()

    rsi = pd.Series(np.nan, index=series.index, dtype="float64")
    valid = avg_gain.notna() & avg_loss.notna()

    both_zero = valid & (avg_gain == 0.0) & (avg_loss == 0.0)
    zero_loss = valid & (avg_loss == 0.0) & (avg_gain > 0.0)
    normal = valid & (avg_loss > 0.0)

    rs = avg_gain[normal] / avg_loss[normal]
    rsi.loc[normal] = 100.0 - (100.0 / (1.0 + rs))
    rsi.loc[zero_loss] = 100.0
    rsi.loc[both_zero] = 50.0
    return rsi


def compute_annualized_return(
    returns: pd.Series,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> float:
    """Compute geometric annualized return (CAGR) from daily returns."""
    clean = pd.to_numeric(returns, errors="coerce").dropna()
    if clean.empty:
        return 0.0
    total_growth = float((1.0 + clean).prod())
    if total_growth <= 0.0:
        return -1.0
    return float(total_growth ** (trading_days / len(clean)) - 1.0)


def compute_annualized_volatility(
    returns: pd.Series,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> float:
    """Compute annualized return volatility (standard deviation * sqrt(252))."""
    clean = pd.to_numeric(returns, errors="coerce").dropna()
    if len(clean) < 2:
        return 0.0
    return float(clean.std(ddof=1) * np.sqrt(trading_days))


def compute_sharpe_ratio(
    annualized_return: float,
    annualized_volatility: float,
    risk_free_rate: float = 0.07,
) -> float | None:
    """Compute Sharpe ratio using annualized return, volatility, and risk-free rate."""
    if annualized_volatility is None or annualized_volatility <= 0.0 or np.isnan(annualized_volatility):
        return None
    return float((annualized_return - risk_free_rate) / annualized_volatility)


def compute_beta(
    stock_returns: pd.Series,
    benchmark_returns: pd.Series,
    min_observations: int = 20,
) -> float | None:
    """Compute OLS beta of a stock's daily returns relative to the benchmark index."""
    aligned = pd.concat(
        [
            pd.to_numeric(stock_returns, errors="coerce").rename("stock"),
            pd.to_numeric(benchmark_returns, errors="coerce").rename("bench"),
        ],
        axis=1,
    ).dropna()

    if len(aligned) < min_observations:
        return None

    bench_var = float(aligned["bench"].var(ddof=1))
    if bench_var <= 0.0 or np.isnan(bench_var):
        return None

    cov = float(aligned["stock"].cov(aligned["bench"]))
    return float(cov / bench_var)
