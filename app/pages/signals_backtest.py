"""Page 5: Signals & Backtest — Golden Cross markers, equity curve vs buy-and-hold, and limitations."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from analytics.backtest import BACKTEST_LIMITATIONS
from app.data_access import load_backtest_curve, load_backtest_summaries
from app.theme import (
    COLORS,
    apply_dark_plotly_theme,
    format_pct,
    render_chart_caption,
    render_how_to_read,
    render_kpi_card,
    render_page_header,
    render_term_help,
)


def render() -> None:
    """Render the Signals & Backtest page."""
    render_page_header(
        "Signals & Backtest",
        "Inspect Golden Cross (SMA 50 > SMA 200) trend signals and compare simulated equity curves against buy-and-hold.",
        badge="Systematic Strategy Lab",
    )
    render_how_to_read(
        [
            "**Crossover Chart**: Green ▲ markers show Golden Cross entries (SMA 50 crossing above SMA 200); red ▼ markers show Death Cross exits to cash.",
            "**Equity Curve**: Simulates ₹100 invested under the 1-day lagged crossover rule versus holding continuously (`Buy & Hold`).",
            "**Limitations**: Review the warning box below the charts before interpreting returns — transaction costs, slippage, and survivorship bias are not modeled.",
        ]
    )

    summaries = load_backtest_summaries()
    if summaries.empty:
        st.warning("No backtest data found. Run `python -m analytics.run_analytics` first.")
        return

    sector_filter = st.session_state.get("global_sector", "All Sectors")
    pool = summaries.copy()
    if sector_filter != "All Sectors":
        filtered_pool = pool[pool["sector"] == sector_filter]
        if not filtered_pool.empty:
            pool = filtered_pool

    options = pool["ticker"].tolist()
    labels = {
        r.ticker: f"{r.ticker} — {r.company_name} ({r.sector})"
        for r in pool.itertuples(index=False)
    }

    default_bt = st.session_state.get("bt_ticker", "NTPC.NS")
    if default_bt not in options:
        default_bt = options[0]

    c_sel, c_help1, c_help2 = st.columns([2.5, 1, 1])
    with c_sel:
        ticker = st.selectbox(
            "Select Ticker for Golden Cross Backtest",
            options=options,
            index=options.index(default_bt),
            format_func=lambda t: labels.get(t, t),
            key="bt_ticker",
        )
    with c_help1:
        render_term_help("Golden Cross")
    with c_help2:
        render_term_help("CAGR")

    row = pool[pool["ticker"] == ticker].iloc[0]
    with st.spinner(f"Loading Golden Cross signals and equity curve for {ticker}..."):
        curve = load_backtest_curve(ticker)

    # KPI comparison strip
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "Strategy Total Return",
            format_pct(row["strategy_total_return"]),
            delta_text=f"Buy & Hold: {format_pct(row['buy_hold_total_return'])}",
            delta_val=row["buy_hold_total_return"],
        )
    with k2:
        render_kpi_card(
            "Strategy CAGR",
            format_pct(row["strategy_cagr"]),
            delta_text=f"Buy & Hold: {format_pct(row['buy_hold_cagr'])}",
            delta_val=row["buy_hold_cagr"],
        )
    with k3:
        render_kpi_card(
            "Max Drawdown",
            format_pct(row["strategy_max_drawdown"]),
            delta_text=f"Buy & Hold: {format_pct(row['buy_hold_max_drawdown'])}",
            delta_val=row["buy_hold_max_drawdown"],
        )
    with k4:
        strat_sh = f"{row['strategy_sharpe']:.2f}" if pd.notna(row["strategy_sharpe"]) else "N/A"
        bh_sh = f"{row['buy_hold_sharpe']:.2f}" if pd.notna(row["buy_hold_sharpe"]) else "N/A"
        render_kpi_card(
            "Trades / Invested",
            f"{int(row['total_trades'])} trades · {row['pct_time_in_market'] * 100:.0f}%",
            sub_muted=f"Sharpe: {strat_sh} vs {bh_sh} (B&H)",
            compact_value=True,
        )

    if curve.empty:
        st.info("Not enough 200-day SMA history to generate signals for this ticker.")
        return

    # Chart 1: Price + SMA 50 + SMA 200 + Golden/Death Cross markers
    golden_pts = curve[curve["signal_event"] == "GOLDEN_CROSS"]
    death_pts = curve[curve["signal_event"] == "DEATH_CROSS"]

    fig_sig = go.Figure()
    fig_sig.add_trace(
        go.Scatter(
            x=curve["trade_date"],
            y=curve["close"],
            name="Close Price",
            mode="lines",
            line=dict(color="rgba(226, 232, 240, 0.85)", width=1.8),
        )
    )
    fig_sig.add_trace(
        go.Scatter(
            x=curve["trade_date"],
            y=curve["sma_50"],
            name="SMA 50",
            mode="lines",
            line=dict(color=COLORS["teal"], width=1.9),
        )
    )
    fig_sig.add_trace(
        go.Scatter(
            x=curve["trade_date"],
            y=curve["sma_200"],
            name="SMA 200",
            mode="lines",
            line=dict(color=COLORS["violet"], width=2.0),
        )
    )
    if not golden_pts.empty:
        fig_sig.add_trace(
            go.Scatter(
                x=golden_pts["trade_date"],
                y=golden_pts["close"],
                name="Golden Cross (Buy)",
                mode="markers",
                marker=dict(
                    symbol="triangle-up",
                    size=13,
                    color=COLORS["gain"],
                    line=dict(width=1.2, color="#FFFFFF"),
                ),
            )
        )
    if not death_pts.empty:
        fig_sig.add_trace(
            go.Scatter(
                x=death_pts["trade_date"],
                y=death_pts["close"],
                name="Death Cross (Exit)",
                mode="markers",
                marker=dict(
                    symbol="triangle-down",
                    size=13,
                    color=COLORS["loss"],
                    line=dict(width=1.2, color="#FFFFFF"),
                ),
            )
        )

    apply_dark_plotly_theme(fig_sig, height=400, title=f"{ticker} — Price & Crossover Signals")
    fig_sig.update_yaxes(title_text="Price (₹)")
    st.plotly_chart(fig_sig, width="stretch", key="signals_price_chart", config={"displayModeBar": False})
    render_chart_caption(
        "Green upward triangles mark Golden Cross entries (SMA 50 crossing above SMA 200); red downward triangles mark Death Cross exits to cash."
    )

    # Chart 2: Equity Curve vs Buy & Hold
    fig_eq = go.Figure()
    fig_eq.add_trace(
        go.Scatter(
            x=curve["trade_date"],
            y=curve["strategy_equity"],
            name="Golden Cross Strategy",
            mode="lines",
            line=dict(color=COLORS["cyan"], width=2.5),
            fill="tozeroy",
            fillcolor="rgba(0, 229, 255, 0.09)",
        )
    )
    fig_eq.add_trace(
        go.Scatter(
            x=curve["trade_date"],
            y=curve["buy_hold_equity"],
            name="Buy & Hold",
            mode="lines",
            line=dict(color=COLORS["violet"], width=2.1, dash="dash"),
        )
    )
    fig_eq.add_hline(y=100.0, line_dash="dot", line_color="rgba(148, 163, 184, 0.35)")
    apply_dark_plotly_theme(fig_eq, height=360, title=f"{ticker} — Equity Curve (Base 100)")
    fig_eq.update_yaxes(title_text="Portfolio Value (Base 100)")
    st.plotly_chart(fig_eq, width="stretch", key="signals_equity_chart", config={"displayModeBar": False})
    render_chart_caption(
        "Growth of ₹100 under the lagged Golden Cross rule (cash when SMA 50 <= SMA 200) versus staying 100% invested via Buy & Hold."
    )

    # Visible Limitations Note
    st.warning(
        "**Backtest Limitations & Methodological Caveats**\n\n"
        + "\n".join(f"- {item}" for item in BACKTEST_LIMITATIONS)
    )
