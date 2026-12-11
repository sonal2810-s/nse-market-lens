"""Unit tests for analytics/validate.py independent metric reconciliation."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from analytics.metrics import (
    compute_annualized_return,
    compute_annualized_volatility,
    compute_beta,
    compute_daily_returns,
    compute_drawdown,
    compute_sharpe_ratio,
)
from analytics.validate import check_reference_closes, recompute_and_compare_metrics


def test_recompute_and_compare_metrics_matches_exact() -> None:
    start = date(2025, 1, 1)
    dates = [start + timedelta(days=i) for i in range(40)]
    bench_close = np.linspace(20000.0, 22000.0, 40) + np.sin(np.arange(40)) * 80.0
    stock_close = np.linspace(1000.0, 1180.0, 40) + np.cos(np.arange(40)) * 12.0

    prices_df = pd.DataFrame(
        {
            "ticker": ["^NSEI"] * 40 + ["TEST.NS"] * 40,
            "trade_date": dates + dates,
            "close": np.concatenate([bench_close, stock_close]),
        }
    )

    bench_rets = compute_daily_returns(pd.Series(bench_close))
    stock_rets = compute_daily_returns(pd.Series(stock_close))

    b_ret = compute_annualized_return(bench_rets)
    b_vol = compute_annualized_volatility(bench_rets)
    s_ret = compute_annualized_return(stock_rets)
    s_vol = compute_annualized_volatility(stock_rets)

    summary_df = pd.DataFrame(
        [
            {
                "ticker": "^NSEI",
                "latest_close": float(bench_close[-1]),
                "annualized_return": b_ret,
                "annualized_volatility": b_vol,
                "sharpe_ratio": compute_sharpe_ratio(b_ret, b_vol, 0.07),
                "max_drawdown": float(compute_drawdown(pd.Series(bench_close)).min()),
                "beta_vs_nifty": 1.0,
            },
            {
                "ticker": "TEST.NS",
                "latest_close": float(stock_close[-1]),
                "annualized_return": s_ret,
                "annualized_volatility": s_vol,
                "sharpe_ratio": compute_sharpe_ratio(s_ret, s_vol, 0.07),
                "max_drawdown": float(compute_drawdown(pd.Series(stock_close)).min()),
                "beta_vs_nifty": compute_beta(stock_rets, bench_rets),
            },
        ]
    )

    discrepancies = recompute_and_compare_metrics(prices_df, summary_df, risk_free_rate=0.07)
    assert discrepancies == []

    # Spot check helper
    issues, checked = check_reference_closes(summary_df, {"^NSEI": float(bench_close[-1]), "TCS.NS": None})
    assert issues == []
    assert checked == 1
