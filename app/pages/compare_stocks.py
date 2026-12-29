"""Page 3: Compare Stocks — Rebased performance, side-by-side metrics, and rolling correlation."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.data_access import load_multi_stock_series, load_performance_summary
from app.theme import (
    COLORS,
    SECTOR_PALETTE,
    apply_dark_plotly_theme,
    format_inr,
    format_pct,
    render_chart_caption,
    render_how_to_read,
    render_page_header,
    render_term_help,
)


@st.fragment
def _compare_fragment(summary_df: pd.DataFrame) -> None:
    sector_filter = st.session_state.get("global_sector", "All Sectors")
    pool_df = summary_df.copy()
    if sector_filter != "All Sectors":
        pool_df = pool_df[(pool_df["sector"] == sector_filter) | (pool_df["is_benchmark"])]

    options = pool_df["ticker"].tolist()
    if len(options) < 2:
        st.info("Select 'All Sectors' or a sector with at least 2 stocks to compare.")
        return

    default_picks = [t for t in st.session_state.get("compare_tickers", ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS"]) if t in options]
    if len(default_picks) < 2:
        default_picks = options[: min(3, len(options))]

    c1, c2 = st.columns([2.2, 1.0])
    with c1:
        selected = st.multiselect(
            "Select 2 or more stocks to compare",
            options=options,
            default=default_picks,
            key="compare_tickers",
        )
    with c2:
        horizon = st.selectbox(
            "Comparison Horizon",
            ["6M", "1Y", "3Y", "5Y", "Max"],
            index=1,
            key="compare_horizon",
        )

    if len(selected) < 2:
        st.info("Pick at least two tickers above to view rebased performance and rolling correlation.")
        return

    with st.spinner("Loading multi-stock comparison..."):
        raw_df = load_multi_stock_series(tuple(selected))

    if raw_df.empty:
        st.warning("No price data returned for the selected tickers.")
        return

    days_map = {"6M": 182, "1Y": 365, "3Y": 365 * 3, "5Y": 365 * 5, "Max": None}
    days = days_map[horizon]
    max_dt = raw_df["trade_date"].max()
    if days is not None:
        raw_df = raw_df[raw_df["trade_date"] >= (max_dt - pd.Timedelta(days=days))]

    piv_close = raw_df.pivot(index="trade_date", columns="ticker", values="close").dropna(how="all")
    piv_ret = raw_df.pivot(index="trade_date", columns="ticker", values="daily_return")

    if piv_close.empty:
        st.info("Insufficient overlapping dates for this horizon.")
        return

    rebased = piv_close.apply(lambda col: (col / col.dropna().iloc[0]) * 100.0 if col.notna().any() else col)

    fig_perf = go.Figure()
    for idx, ticker in enumerate(selected):
        if ticker not in rebased.columns:
            continue
        fig_perf.add_trace(
            go.Scatter(
                x=rebased.index,
                y=rebased[ticker],
                name=ticker,
                mode="lines",
                line=dict(color=SECTOR_PALETTE[idx % len(SECTOR_PALETTE)], width=2.4),
            )
        )
    fig_perf.add_hline(y=100.0, line_dash="dot", line_color="rgba(148, 163, 184, 0.35)")
    apply_dark_plotly_theme(fig_perf, height=400, title=f"Rebased Total Price Performance (Start = 100 · {horizon})")
    fig_perf.update_yaxes(title_text="Indexed Value (Base 100)")
    st.plotly_chart(fig_perf, width="stretch", key="compare_rebased_chart", config={"displayModeBar": False})
    render_chart_caption(
        "Shows how ₹100 invested in each stock at the start of the selected window would have grown side by side."
    )

    # Side-by-side metrics comparison table
    st.subheader("Side-by-Side Risk & Return Metrics")
    comp = summary_df[summary_df["ticker"].isin(selected)].copy()
    table_df = pd.DataFrame(
        {
            "Ticker": comp["ticker"],
            "Company": comp["company_name"],
            "Sector": comp["sector"],
            "Close": comp["latest_close"].map(format_inr),
            "1M": comp["return_1m"].map(format_pct),
            "1Y": comp["return_1y"].map(format_pct),
            "Ann. Return": comp["annualized_return"].map(format_pct),
            "Volatility": comp["annualized_volatility"].map(lambda x: format_pct(x, show_sign=False)),
            "Sharpe": comp["sharpe_ratio"].map(lambda x: f"{x:.2f}" if pd.notna(x) else "N/A"),
            "Beta": comp["beta_vs_nifty"].map(lambda x: f"{x:.2f}" if pd.notna(x) else "N/A"),
            "Max Drawdown": comp["max_drawdown"].map(format_pct),
        }
    )
    st.dataframe(
        table_df,
        width="stretch",
        hide_index=True,
        column_config={
            "Ticker": st.column_config.TextColumn("Ticker", pinned=True, width="small"),
            "Company": st.column_config.TextColumn("Company", width="medium"),
        },
    )
    st.caption("Tip: Swipe or scroll horizontally to view all columns on narrow screens.")

    # Rolling Correlation
    st.subheader("60-Day Rolling Return Correlation")
    rcols = st.columns([1.2, 1.2, 1.6])
    with rcols[0]:
        pair_a = st.selectbox("Primary Stock", selected, index=0, key="corr_pair_a")
    with rcols[1]:
        remaining = [t for t in selected if t != pair_a]
        pair_b = st.selectbox("Compare Against", remaining, index=0, key="corr_pair_b")
    with rcols[2]:
        window = st.slider("Rolling Window (Trading Days)", 20, 180, 60, step=10, key="corr_window")

    if pair_a in piv_ret.columns and pair_b in piv_ret.columns:
        rolling_corr = piv_ret[pair_a].rolling(window).corr(piv_ret[pair_b]).dropna()
        if rolling_corr.empty:
            st.info("Not enough overlapping days to compute rolling correlation for this window.")
        else:
            fig_rc = go.Figure()
            fig_rc.add_trace(
                go.Scatter(
                    x=rolling_corr.index,
                    y=rolling_corr.values,
                    name=f"{pair_a} vs {pair_b}",
                    mode="lines",
                    line=dict(color=COLORS["violet"], width=2.2),
                    fill="tozeroy",
                    fillcolor="rgba(139, 92, 246, 0.14)",
                )
            )
            fig_rc.add_hline(y=0.0, line_dash="dot", line_color="rgba(148, 163, 184, 0.4)")
            apply_dark_plotly_theme(
                fig_rc,
                height=310,
                title=f"{window}-Day Rolling Correlation: {pair_a} vs {pair_b}",
            )
            fig_rc.update_yaxes(title_text="Correlation (-1 to +1)", range=[-1.05, 1.05])
            st.plotly_chart(fig_rc, width="stretch", key="compare_rolling_corr_chart", config={"displayModeBar": False})
            render_chart_caption(
                f"Tracks how tightly {pair_a} and {pair_b} daily returns moved together over a moving {window}-day window (+1 = lockstep, 0 = independent)."
            )


def render() -> None:
    """Render the Compare Stocks page."""
    render_page_header(
        "Compare Stocks",
        "Benchmark multiple NSE stocks on a rebased 100 scale, compare risk-adjusted metrics, and inspect rolling co-movement.",
        badge="Relative Performance",
    )
    render_how_to_read(
        [
            "**Rebased Performance**: Normalizes all selected stocks to 100 on the first day of your chosen horizon so ₹100 growth is directly comparable.",
            "**Side-by-Side Table**: Compares trailing returns, annualized volatility, Sharpe ratio, beta, and max drawdown across picks.",
            "**Rolling Correlation**: Shows how tightly two stocks' daily returns moved together over a sliding window (+1 = lockstep, 0 = uncorrelated).",
        ]
    )

    t1, t2, t3, t4 = st.columns([1.4, 1.1, 1.5, 2.0])
    with t1:
        render_term_help("Sharpe Ratio")
    with t2:
        render_term_help("Beta")
    with t3:
        render_term_help("Max Drawdown")

    summary_df = load_performance_summary()
    if summary_df.empty:
        st.warning("No performance summary data available.")
        return

    _compare_fragment(summary_df)
