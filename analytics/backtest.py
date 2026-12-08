"""Golden Cross (SMA 50 / SMA 200) signal detection and backtest vs buy-and-hold.

Limitations (documented honestly for users):
1. No transaction costs, brokerage, STT, GST, stamp duty, or slippage modeled.
2. Execution/look-ahead caveat: signals computed on day t close take effect on day t+1
   returns via a 1-day lag, assuming frictionless execution at close prices.
3. Survivorship bias: backtested on current Nifty 50 constituents only.
4. Data source: yfinance (unofficial Yahoo Finance feed) may have corporate-action quirks.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from analytics.metrics import (
    compute_annualized_return,
    compute_annualized_volatility,
    compute_drawdown,
    compute_sharpe_ratio,
)

BACKTEST_LIMITATIONS: tuple[str, ...] = (
    "No transaction costs, STT, brokerage, taxes, or slippage are included.",
    "Signals observed at day t close apply from day t+1 via a 1-day shift, but assume frictionless close-price execution.",
    "Survivorship bias: only current Nifty 50 constituents are evaluated over the 5+ year lookback.",
    "Price history comes from yfinance (unofficial Yahoo Finance wrapper), not an exchange-certified feed.",
)


@dataclass(frozen=True)
class BacktestSummary:
    """Summary statistics comparing Golden Cross trend-following vs buy-and-hold."""

    ticker: str
    start_date: object
    end_date: object
    total_trades: int
    strategy_total_return: float
    buy_hold_total_return: float
    strategy_cagr: float
    buy_hold_cagr: float
    strategy_max_drawdown: float
    buy_hold_max_drawdown: float
    strategy_sharpe: float | None
    buy_hold_sharpe: float | None
    pct_time_in_market: float


def run_golden_cross_backtest(
    df: pd.DataFrame,
    ticker: str,
    risk_free_rate: float = 0.07,
) -> tuple[pd.DataFrame, BacktestSummary | None]:
    """Run a Golden Cross (SMA 50 > SMA 200) backtest over a single ticker's time series.

    Expected columns in df: trade_date, close, sma_50, sma_200, daily_return (sorted by trade_date).
    Returns (equity_curve_df, BacktestSummary).
    """
    if df.empty:
        return pd.DataFrame(), None

    work = df.sort_values("trade_date").reset_index(drop=True).copy()
    valid_mask = work["sma_50"].notna() & work["sma_200"].notna() & work["close"].notna()
    work = work.loc[valid_mask].reset_index(drop=True)
    if len(work) < 2:
        return pd.DataFrame(), None

    work["daily_return"] = work["close"].pct_change().fillna(0.0)

    above = (work["sma_50"] > work["sma_200"]).astype(int)
    prev_above = above.shift(1)

    golden = (above == 1) & (prev_above == 0)
    death = (above == 0) & (prev_above == 1)

    signal_event = np.where(golden, "GOLDEN_CROSS", np.where(death, "DEATH_CROSS", None))

    # Shift signal by 1 day to avoid same-day look-ahead bias
    position = above.shift(1).fillna(0).astype(int)
    strategy_ret = position * work["daily_return"]
    buy_hold_ret = work["daily_return"]

    strategy_equity = 100.0 * (1.0 + strategy_ret).cumprod()
    buy_hold_equity = 100.0 * (1.0 + buy_hold_ret).cumprod()

    curve = pd.DataFrame(
        {
            "ticker": ticker,
            "trade_date": work["trade_date"],
            "close": work["close"].astype(float),
            "sma_50": work["sma_50"].astype(float),
            "sma_200": work["sma_200"].astype(float),
            "position": position,
            "signal_event": signal_event,
            "strategy_equity": strategy_equity.astype(float),
            "buy_hold_equity": buy_hold_equity.astype(float),
        }
    )

    strat_dd = float(compute_drawdown(strategy_equity).min())
    bh_dd = float(compute_drawdown(buy_hold_equity).min())

    strat_cagr = compute_annualized_return(strategy_ret.iloc[1:])
    bh_cagr = compute_annualized_return(buy_hold_ret.iloc[1:])

    strat_vol = compute_annualized_volatility(strategy_ret.iloc[1:])
    bh_vol = compute_annualized_volatility(buy_hold_ret.iloc[1:])

    summary = BacktestSummary(
        ticker=ticker,
        start_date=work["trade_date"].iloc[0],
        end_date=work["trade_date"].iloc[-1],
        total_trades=int(golden.sum()),
        strategy_total_return=float(strategy_equity.iloc[-1] / 100.0 - 1.0),
        buy_hold_total_return=float(buy_hold_equity.iloc[-1] / 100.0 - 1.0),
        strategy_cagr=strat_cagr,
        buy_hold_cagr=bh_cagr,
        strategy_max_drawdown=strat_dd,
        buy_hold_max_drawdown=bh_dd,
        strategy_sharpe=compute_sharpe_ratio(strat_cagr, strat_vol, risk_free_rate),
        buy_hold_sharpe=compute_sharpe_ratio(bh_cagr, bh_vol, risk_free_rate),
        pct_time_in_market=float(position.mean()),
    )
    return curve, summary
