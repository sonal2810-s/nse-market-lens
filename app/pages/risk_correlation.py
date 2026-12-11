"""Page 4: Risk & Correlation — Risk-Return scatter, correlation heatmap, and drawdown curves."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.data_access import (
    load_correlation_matrix,
    load_multi_stock_series,
    load_performance_summary,
)
from app.theme import (
    SECTOR_PALETTE,
    apply_dark_plotly_theme,
    render_chart_caption,
    render_how_to_read,
    render_page_header,
    render_term_help,
)
from ingestion.config import BENCHMARK_TICKER


@st.fragment
def _scatter_and_heatmap_fragment(summary_df: pd.DataFrame, corr_df: pd.DataFrame) -> None:
    sector_filter = st.session_state.get("global_sector", "All Sectors")
    equities = summary_df[~summary_df["is_benchmark"]].copy()
    if sector_filter != "All Sectors":
        equities = equities[equities["sector"] == sector_filter]

    if equities.empty:
        st.info("No stocks match the selected sector filter.")
        return

    st.subheader("Risk vs Return Landscape")
    plot_df = equities.copy()
    plot_df["vol_pct"] = (plot_df["annualized_volatility"] * 100.0).round(2)
    plot_df["ret_pct"] = (plot_df["annualized_return"] * 100.0).round(2)
    plot_df["max_dd_pct"] = (plot_df["max_drawdown"] * 100.0).round(2)
    plot_df["short_ticker"] = plot_df["ticker"].str.replace(".NS", "", regex=False)
    plot_df["bubble_size"] = plot_df["avg_volume_30d"].clip(lower=1000.0).pow(0.35)

    fig_scatter = px.scatter(
        plot_df,
        x="vol_pct",
        y="ret_pct",
        size="bubble_size",
        color="sector",
        text="short_ticker",
        color_discrete_sequence=SECTOR_PALETTE,
        custom_data=[
            "ticker",
            "company_name",
            "sharpe_ratio",
            "beta_vs_nifty",
            "max_dd_pct",
            "avg_volume_30d",
        ],
        size_max=34,
    )
    fig_scatter.update_traces(
        textposition="top center",
        textfont=dict(family="JetBrains Mono, monospace", size=10, color="#E2E8F0"),
        marker=dict(line=dict(width=1.2, color="rgba(255,255,255,0.35)"), opacity=0.88),
        hovertemplate=(
            "<b>%{customdata[0]}</b> — %{customdata[1]}<br>"
            "Ann. Return: %{y:+.2f}%<br>"
            "Ann. Volatility: %{x:.2f}%<br>"
            "Sharpe: %{customdata[2]:.2f} | Beta: %{customdata[3]:.2f}<br>"
            "Max Drawdown: %{customdata[4]:.2f}%<br>"
            "30D Avg Vol: %{customdata[5]:,.0f}<extra></extra>"
        ),
    )
    fig_scatter.add_hline(y=7.0, line_dash="dot", line_color="rgba(20, 184, 166, 0.45)", annotation_text="7% G-sec Rf")
    apply_dark_plotly_theme(fig_scatter, height=450)
    fig_scatter.update_layout(hovermode="closest")
    fig_scatter.update_xaxes(title_text="Annualized Volatility (%)")
    fig_scatter.update_yaxes(title_text="Annualized Return (%)")
    st.plotly_chart(fig_scatter, width="stretch", key="risk_return_scatter", config={"displayModeBar": False})
    render_chart_caption(
        "Each bubble is a stock positioned by annualized volatility (risk) vs CAGR (return); bubble size reflects 30-day average traded volume."
    )

    # Correlation Heatmap
    st.subheader("Return Correlation Heatmap")
    if corr_df.empty:
        st.info("Correlation matrix has not been computed yet.")
    else:
        available = [t for t in equities["ticker"].tolist() if t in corr_df.index]
        if BENCHMARK_TICKER in corr_df.index:
            available = [BENCHMARK_TICKER] + available
        sub_corr = corr_df.loc[available, available]
        short_labels = [t.replace(".NS", "") for t in sub_corr.index]

        fig_hm = go.Figure(
            data=go.Heatmap(
                z=sub_corr.values,
                x=short_labels,
                y=short_labels,
                colorscale=[
                    [0.0, "#EF4444"],
                    [0.5, "#0F172A"],
                    [1.0, "#14B8A6"],
                ],
                zmin=-0.3,
                zmax=1.0,
                hovertemplate="%{y} vs %{x}<br>Correlation: %{z:.2f}<extra></extra>",
                colorbar=dict(title="Corr"),
            )
        )
        apply_dark_plotly_theme(fig_hm, height=max(460, min(720, 22 * len(short_labels) + 140)))
        fig_hm.update_layout(hovermode="closest")
        fig_hm.update_xaxes(tickangle=-45)
        st.plotly_chart(fig_hm, width="stretch", key="risk_corr_heatmap", config={"displayModeBar": False})
        render_chart_caption(
            "Pairwise Pearson correlation of daily returns; teal indicates stocks moving together, while darker/red cells offer stronger diversification."
        )


@st.fragment
def _drawdown_fragment(summary_df: pd.DataFrame) -> None:
    st.subheader("Historical Drawdown Comparison")
    options = summary_df["ticker"].tolist()
    defaults = [t for t in st.session_state.get("dd_compare_tickers", ["^NSEI", "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS"]) if t in options]
    if not defaults:
        defaults = options[:3]

    picks = st.multiselect(
        "Select stocks to compare underwater drawdowns",
        options=options,
        default=defaults,
        key="dd_compare_tickers",
    )
    if not picks:
        st.info("Select at least one ticker to plot its drawdown history.")
        return

    with st.spinner("Loading drawdown series..."):
        ts = load_multi_stock_series(tuple(picks))

    if ts.empty:
        st.info("No drawdown records found.")
        return

    fig_dd = go.Figure()
    for idx, ticker in enumerate(picks):
        sub = ts[ts["ticker"] == ticker]
        if sub.empty:
            continue
        fig_dd.add_trace(
            go.Scatter(
                x=sub["trade_date"],
                y=sub["drawdown"] * 100.0,
                name=ticker,
                mode="lines",
                line=dict(color=SECTOR_PALETTE[idx % len(SECTOR_PALETTE)], width=2.0),
                fill="tozeroy" if len(picks) == 1 else None,
                fillcolor="rgba(239, 68, 68, 0.14)",
            )
        )
    apply_dark_plotly_theme(fig_dd, height=360)
    fig_dd.update_yaxes(title_text="Drawdown from Peak (%)")
    st.plotly_chart(fig_dd, width="stretch", key="risk_drawdown_chart", config={"displayModeBar": False})
    render_chart_caption(
        "Underwater curve showing how far each stock fell below its all-time high within the tracked period; 0% marks a new peak."
    )


def render() -> None:
    """Render the Risk & Correlation page."""
    render_page_header(
        "Risk & Correlation",
        "Evaluate risk-return efficiency, cross-stock diversification, and historical peak-to-trough drawdowns.",
        badge="Portfolio Analytics",
    )
    render_how_to_read(
        [
            "**Risk vs Return Scatter**: Stocks in the upper-left delivered higher annualized return per unit of volatility; the dashed line marks the 7% G-sec benchmark.",
            "**Correlation Heatmap**: Teal cells indicate pairs that move together; darker or red cells provide better diversification.",
            "**Drawdown Comparison**: Tracks how deeply each stock fell from its running peak; shallower curves recover faster.",
        ]
    )

    h1, h2, h3, h4 = st.columns([1, 1, 1, 3])
    with h1:
        render_term_help("Volatility")
    with h2:
        render_term_help("Sharpe Ratio")
    with h3:
        render_term_help("Max Drawdown")

    summary_df = load_performance_summary()
    corr_df = load_correlation_matrix()

    if summary_df.empty:
        st.warning("No analytics data found.")
        return

    _scatter_and_heatmap_fragment(summary_df, corr_df)
    _drawdown_fragment(summary_df)
