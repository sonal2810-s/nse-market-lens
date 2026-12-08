"""Unit tests for ingestion windowing, normalization, and retry logic."""

from __future__ import annotations

from datetime import date
from unittest.mock import patch

import pandas as pd
import pytest

from ingestion.ingest import (
    compute_fetch_window,
    fetch_ticker_with_retry,
    normalize_ohlcv_dataframe,
)


def test_compute_fetch_window_initial_backfill() -> None:
    ref = date(2026, 12, 8)
    window = compute_fetch_window(latest_date=None, history_years=5, today=ref)
    assert window is not None
    start_dt, end_dt = window
    assert (ref - start_dt).days >= 5 * 365
    assert end_dt == date(2026, 12, 9)


def test_compute_fetch_window_incremental() -> None:
    ref = date(2026, 12, 8)
    window = compute_fetch_window(latest_date=date(2026, 12, 5), history_years=5, today=ref)
    assert window == (date(2026, 12, 6), date(2026, 12, 9))


def test_compute_fetch_window_up_to_date_returns_none() -> None:
    ref = date(2026, 12, 8)
    assert compute_fetch_window(latest_date=ref, history_years=5, today=ref) is None


def test_normalize_ohlcv_handles_multiindex_and_dedup() -> None:
    idx = pd.to_datetime(["2026-12-04", "2026-12-05", "2026-12-05"])
    cols = pd.MultiIndex.from_tuples(
        [
            ("Open", "TCS.NS"),
            ("High", "TCS.NS"),
            ("Low", "TCS.NS"),
            ("Close", "TCS.NS"),
            ("Adj Close", "TCS.NS"),
            ("Volume", "TCS.NS"),
        ]
    )
    df = pd.DataFrame(
        [
            [4000.0, 4050.0, 3990.0, 4030.0, 4030.0, 1200000],
            [4035.0, 4080.0, 4010.0, 4060.0, 4060.0, 1500000],
            [4035.0, 4085.0, 4010.0, 4070.0, 4070.0, 1600000],
        ],
        index=idx,
        columns=cols,
    )
    df.index.name = "Date"

    out = normalize_ohlcv_dataframe(df, "TCS.NS")
    assert len(out) == 2
    assert list(out.columns) == [
        "ticker",
        "trade_date",
        "open",
        "high",
        "low",
        "close",
        "adj_close",
        "volume",
    ]
    assert out.iloc[-1]["close"] == 4070.0
    assert out.iloc[-1]["trade_date"] == date(2026, 12, 5)


def test_fetch_ticker_with_retry_recovers_after_transient_error() -> None:
    idx = pd.to_datetime(["2026-12-05"])
    sample_df = pd.DataFrame(
        {
            "Open": [100.0],
            "High": [105.0],
            "Low": [99.0],
            "Close": [104.0],
            "Adj Close": [104.0],
            "Volume": [50000],
        },
        index=idx,
    )
    sample_df.index.name = "Date"

    calls = {"count": 0}

    def fake_download(**kwargs):
        calls["count"] += 1
        if calls["count"] < 2:
            raise ConnectionError("Transient Yahoo rate limit")
        return sample_df

    with patch("ingestion.ingest.yf.download", side_effect=fake_download), patch("ingestion.ingest.time.sleep"):
        out = fetch_ticker_with_retry(
            ticker="INFY.NS",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 6),
            max_retries=3,
            base_delay_seconds=0.01,
        )

    assert calls["count"] == 2
    assert len(out) == 1
    assert out.iloc[0]["ticker"] == "INFY.NS"


def test_fetch_ticker_with_retry_raises_after_exhaustion() -> None:
    with patch("ingestion.ingest.yf.download", side_effect=RuntimeError("Boom")), patch("ingestion.ingest.time.sleep"):
        with pytest.raises(RuntimeError, match="Exhausted 2 retries"):
            fetch_ticker_with_retry(
                ticker="INFY.NS",
                start_date=date(2026, 12, 1),
                end_date=date(2026, 12, 6),
                max_retries=2,
                base_delay_seconds=0.01,
            )
