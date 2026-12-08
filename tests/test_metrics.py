"""Unit tests for financial metric calculations (returns, drawdown, RSI, Sharpe, beta)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from analytics.metrics import (
    compute_annualized_return,
    compute_annualized_volatility,
    compute_beta,
    compute_daily_returns,
    compute_drawdown,
    compute_rsi,
    compute_sharpe_ratio,
)


def test_compute_daily_returns() -> None:
    prices = pd.Series([100.0, 110.0, 99.0])
    rets = compute_daily_returns(prices)
    assert pd.isna(rets.iloc[0])
    assert rets.iloc[1] == pytest.approx(0.10)
    assert rets.iloc[2] == pytest.approx(-0.10)


def test_compute_drawdown_tracks_peak_to_trough() -> None:
    prices = pd.Series([100.0, 120.0, 90.0, 108.0, 130.0])
    dd = compute_drawdown(prices)
    assert dd.iloc[0] == pytest.approx(0.0)
    assert dd.iloc[1] == pytest.approx(0.0)
    assert dd.iloc[2] == pytest.approx((90.0 / 120.0) - 1.0)  # -25%
    assert dd.iloc[3] == pytest.approx((108.0 / 120.0) - 1.0)  # -10%
    assert dd.iloc[4] == pytest.approx(0.0)


def test_compute_rsi_monotonic_up_approaches_100() -> None:
    prices = pd.Series(np.arange(100.0, 130.0, 1.0))
    rsi = compute_rsi(prices, period=14)
    assert rsi.iloc[:14].isna().all()
    assert rsi.iloc[14:].notna().all()
    assert rsi.iloc[-1] == pytest.approx(100.0)


def test_compute_rsi_monotonic_down_is_0() -> None:
    prices = pd.Series(np.arange(150.0, 120.0, -1.0))
    rsi = compute_rsi(prices, period=14)
    assert rsi.iloc[-1] == pytest.approx(0.0)


def test_compute_rsi_flat_series_is_50() -> None:
    prices = pd.Series([100.0] * 25)
    rsi = compute_rsi(prices, period=14)
    assert rsi.iloc[-1] == pytest.approx(50.0)


def test_compute_rsi_bounds_on_alternating_series() -> None:
    prices = pd.Series([100.0 + (2.0 if i % 2 == 0 else -1.0) for i in range(40)])
    rsi = compute_rsi(prices, period=14)
    valid = rsi.dropna()
    assert ((valid >= 0.0) & (valid <= 100.0)).all()


def test_annualized_return_vol_and_sharpe() -> None:
    # Constant +0.1% daily return for 252 days
    rets = pd.Series([0.001] * 252)
    ann_ret = compute_annualized_return(rets, trading_days=252)
    assert ann_ret == pytest.approx((1.001**252) - 1.0)
    assert compute_annualized_volatility(rets) == pytest.approx(0.0)
    assert compute_sharpe_ratio(ann_ret, 0.0) is None

    vol_rets = pd.Series([0.01, -0.005] * 126)
    ann_vol = compute_annualized_volatility(vol_rets)
    assert ann_vol > 0.0
    sharpe = compute_sharpe_ratio(0.17, ann_vol, risk_free_rate=0.07)
    assert sharpe == pytest.approx(0.10 / ann_vol)


def test_compute_beta() -> None:
    bench = pd.Series(np.linspace(-0.02, 0.025, 60))
    stock = 1.5 * bench + 0.0005
    beta = compute_beta(stock, bench)
    assert beta == pytest.approx(1.5, rel=1e-6)
