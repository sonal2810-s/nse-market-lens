"""Unit tests for Golden Cross signal detection and backtesting."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from analytics.backtest import run_golden_cross_backtest


def test_golden_cross_signal_and_lagged_position() -> None:
    start = date(2025, 1, 1)
    dates = [start + timedelta(days=i) for i in range(6)]
    # Day 0-1: sma_50 < sma_200 (bearish)
    # Day 2: sma_50 crosses above sma_200 (GOLDEN_CROSS) -> position becomes 1 on day 3
    # Day 4: sma_50 crosses below sma_200 (DEATH_CROSS) -> position becomes 0 on day 5
    df = pd.DataFrame(
        {
            "trade_date": dates,
            "close": [100.0, 100.0, 100.0, 110.0, 110.0, 90.0],
            "sma_50": [95.0, 98.0, 102.0, 105.0, 98.0, 96.0],
            "sma_200": [100.0, 100.0, 100.0, 100.0, 100.0, 100.0],
        }
    )

    curve, summary = run_golden_cross_backtest(df, "TEST.NS", risk_free_rate=0.07)
    assert summary is not None
    assert summary.total_trades == 1
    assert curve.loc[2, "signal_event"] == "GOLDEN_CROSS"
    assert curve.loc[4, "signal_event"] == "DEATH_CROSS"
    # Position is lagged by 1 day:
    assert list(curve["position"]) == [0, 0, 0, 1, 1, 0]
    # Strategy captures +10% on day 3 and avoids -18.18% drop on day 5
    assert summary.strategy_total_return == pytest.approx(0.10)
    assert summary.buy_hold_total_return == pytest.approx(-0.10)
