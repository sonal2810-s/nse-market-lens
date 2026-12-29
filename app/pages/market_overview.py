"""Page 1: Market Overview — Nifty 50 KPI strip, trend chart, top movers, and sector heatmap."""

from __future__ import annotations

import html
from datetime import timedelta

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.data_access import (
    load_performance_summary,
    load_price_and_metrics,
    load_sector_performance,
)
from app.theme import (
    COLORS,
    apply_dark_plotly_theme,
    delta_class,
    format_inr,
    format_pct,
    render_chart_caption,
    render_how_to_read,
    render_kpi_card,
    render_page_header,
    render_sparkline_figure,
    render_term_help,
)
from ingestion.config import BENCHMARK_TICKER


def _render_mover_cards(df: pd.DataFrame, empty_msg: str) -> None:
    if df.empty:
        st.info(empty_msg)
        return
    for row in df.itertuples(index=False):
        chg = row.daily_change_pct
        cls = delta_class(chg)
        delta_str = format_pct(chg)
        price_str = format_inr(row.latest_close)
        st.markdown(
            f"""
            <div class="mover-card">
                <div>
                    <div class="mover-ticker">{html.escape(row.ticker.replace('.NS', ''))}</div>
                    <div class="mover-company">{html.escape(row.company_name)} · {html.escape(row.sector)}</div>
                </div>
                <div>
                    <div class="mover-price">{html.escape(price_str)}</div>
                    <div class="mover-delta {cls}">{html.escape(delta_str)}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


@st.fragment
def _nifty_trend_fragment(nifty_df: pd.DataFrame) -> None:
    st.subheader("Nifty 50 Trend")
    if nifty_df.empty:
        st.info("Nifty 50 (^NSEI) history is not available yet.")
        return

    ranges = {"1M": 30, "6M": 182, "1Y": 365, "5Y": 365 * 5, "Max": None}
    selected_range = st.segmented_control(
        "Range",
        options=list(ranges.keys()),
        default=st.session_state.get("nifty_range", "1Y"),
        key="nifty_range",
        label_visibility="collapsed",
    )
    if selected_range is None:
        selected_range = "1Y"

    max_dt = nifty_df["trade_date"].max()
    days = ranges[selected_range]
    filtered = (
        nifty_df[nifty_df["trade_date"] >= (max_dt - timedelta(days=days))]
        if days is not None
        else nifty_df
    )

    if filtered.empty:
        st.info("No data points in selected range.")
        return

    first_val = float(filtered["close"].iloc[0])
    last_val = float(filtered["close"].iloc[-1])
    is_up = last_val >= first_val
    line_color = COLORS["teal"] if is_up else COLORS["loss"]
    fill_rgba = "rgba(20, 184, 166, 0.14)" if is_up else "rgba(239, 68, 68, 0.14)"

    y_min = float(filtered["close"].min())
    y_max = float(filtered["close"].max())
    pad = max((y_max - y_min) * 0.08, y_max * 0.005)
    y_low = y_min - pad
    y_high = y_max + pad

    fig = go.Figure()
    # Baseline trace at y_low so fill stays inside zoomed Y-axis without pulling axis to 0
    fig.add_trace(
        go.Scatter(
            x=filtered["trade_date"],
            y=[y_low] * len(filtered),
            mode="lines",
            line=dict(width=0),
            hoverinfo="skip",
            showlegend=False,
        )
    )
    # Soft glow underlay
    fig.add_trace(
        go.Scatter(
            x=filtered["trade_date"],
            y=filtered["close"],
            mode="lines",
            line=dict(color="rgba(0, 229, 255, 0.22)" if is_up else "rgba(239, 68, 68, 0.22)", width=7),
            hoverinfo="skip",
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=filtered["trade_date"],
            y=filtered["close"],
            name="Nifty 50",
            mode="lines",
            line=dict(color=line_color, width=2.4),
            fill="tonexty",
            fillcolor=fill_rgba,
            hovertemplate="<b>%{x|%d %b %Y}</b><br>Close: %{y:,.2f}<extra></extra>",
        )
    )
    apply_dark_plotly_theme(fig, height=370)
    fig.update_yaxes(title_text="Index Level", range=[y_low, y_high], autorange=False)
    st.plotly_chart(fig, width="stretch", key="nifty_trend_chart", config={"displayModeBar": False})
    render_chart_caption(
        f"Nifty 50 closing level over the {selected_range} window ({filtered['trade_date'].iloc[0]:%d %b %Y} to {filtered['trade_date'].iloc[-1]:%d %b %Y})."
    )


@st.fragment
def _sector_heatmap_fragment(equities_df: pd.DataFrame) -> None:
    st.subheader("Sector Performance Heatmap")
    if equities_df.empty:
        st.info("No sector data available.")
        return

    period_map = {
        "1D": "daily_change_pct",
        "1M": "return_1m",
        "6M": "return_6m",
        "1Y": "return_1y",
        "5Y": "return_5y",
    }
    period = st.segmented_control(
        "Return Period",
        options=list(period_map.keys()),
        default=st.session_state.get("heatmap_period", "1Y"),
        key="heatmap_period",
        label_visibility="collapsed",
    )
    if period is None:
        period = "1Y"
    col = period_map[period]

    plot_df = equities_df.copy()
    plot_df["ret_pct"] = (plot_df[col].fillna(0.0) * 100.0).round(2)
    plot_df["short_ticker"] = plot_df["ticker"].str.replace(".NS", "", regex=False)
    plot_df["tile_size"] = plot_df["avg_volume_30d"].clip(lower=1.0).pow(0.25)

    fig = px.treemap(
        plot_df,
        path=[px.Constant("NSE Tracked Universe"), "sector", "short_ticker"],
        values="tile_size",
        color="ret_pct",
        color_continuous_scale=["#DC2626", "#1E293B", "#16A34A"],
        color_continuous_midpoint=0.0,
        custom_data=["company_name", "ret_pct", "latest_close"],
    )
    fig.update_traces(
        texttemplate="<b>%{label}</b><br>%{customdata[1]:+.2f}%",
        textfont=dict(family="Inter, sans-serif", size=12, color="#F8FAFC"),
        hovertemplate=(
            "<b>%{label}</b><br>%{customdata[0]}<br>"
            f"{period} Return: " + "%{customdata[1]:+.2f}%<br>"
            "Latest Close: ₹%{customdata[2]:,.2f}<extra></extra>"
        ),
        marker=dict(line=dict(width=1.5, color="#0B0F1A")),
    )
    apply_dark_plotly_theme(fig, height=460)
    fig.update_layout(uniformtext=dict(minsize=10, mode="hide"), margin=dict(l=8, r=8, t=18, b=52))
    fig.update_coloraxes(
        colorbar=dict(
            title=f"{period} %",
            orientation="h",
            y=-0.12,
            x=0.5,
            xanchor="center",
            thickness=12,
            len=0.75,
        )
    )
    st.plotly_chart(fig, width="stretch", key="sector_heatmap_chart", config={"displayModeBar": False})
    render_chart_caption(
        f"Interactive treemap grouping tracked stocks by sector, colored from red (loss) to green (gain) over {period}."
    )


def render() -> None:
    """Render the Market Overview page."""
    render_page_header(
        "Market Overview",
        "Pulse of the Nifty 50 index, top daily movers, and sector rotation across tracked NSE blue-chips.",
        badge="Live PostgreSQL Marts",
    )
    render_how_to_read(
        [
            "**Hero KPI Strip**: Shows the latest Nifty 50 (`^NSEI`) closing level, daily % move, 1M and 1Y trailing returns, and sparklines.",
            "**Nifty 50 Trend**: Use the `1M / 6M / 1Y / 5Y / Max` pills to zoom without reloading the page.",
            "**Top Gainers & Losers**: Ranked by the latest trading day's percentage return (green ▲ = gain, red ▼ = loss).",
            "**Sector Performance Heatmap**: Tile size reflects recent volume; color shifts from red (loss) to green (gain) over the selected period.",
        ]
    )
    h1, h2 = st.columns([1, 5])
    with h1:
        render_term_help("CAGR")

    with st.spinner("Loading market summary..."):
        summary_df = load_performance_summary()
        nifty_df = load_price_and_metrics(BENCHMARK_TICKER)
        _ = load_sector_performance()

    if summary_df.empty:
        st.warning("No summary data found. Run the ingestion and analytics pipeline first.")
        return

    sector_filter = st.session_state.get("global_sector", "All Sectors")
    nifty_row = summary_df[summary_df["ticker"] == BENCHMARK_TICKER]
    equities_df = summary_df[~summary_df["is_benchmark"]].copy()
    if sector_filter != "All Sectors":
        equities_df = equities_df[equities_df["sector"] == sector_filter]

    # Hero KPI Strip
    if not nifty_row.empty:
        n = nifty_row.iloc[0]
        spark_30 = nifty_df["close"].tail(30).tolist() if not nifty_df.empty else []
        spark_1y = nifty_df["close"].tail(252).tolist() if not nifty_df.empty else []

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            render_kpi_card(
                "Nifty 50 Level",
                f"{n['latest_close']:,.2f}",
                sub_muted=f"As of {n['latest_date']:%d %b %Y}",
            )
            if spark_30:
                st.plotly_chart(
                    render_sparkline_figure(spark_30, positive=(n["daily_change_pct"] or 0) >= 0),
                    width="stretch",
                    key="spark_nifty_level",
                    config={"displayModeBar": False},
                )
        with c2:
            render_kpi_card(
                "Daily Change",
                format_pct(n["daily_change_pct"]),
                sub_muted=f"52W Range: {n['low_52w']:,.0f} – {n['high_52w']:,.0f}",
            )
            st.markdown("<div style='height: 64px'></div>", unsafe_allow_html=True)
        with c3:
            render_kpi_card(
                "1M Return",
                format_pct(n["return_1m"]),
                sub_muted="30-day trailing move",
            )
            if spark_30:
                st.plotly_chart(
                    render_sparkline_figure(spark_30, positive=(n["return_1m"] or 0) >= 0),
                    width="stretch",
                    key="spark_nifty_1m",
                    config={"displayModeBar": False},
                )
        with c4:
            render_kpi_card(
                "1Y Return",
                format_pct(n["return_1y"]),
                delta_text=f"CAGR (Full): {format_pct(n['annualized_return'])}",
                delta_val=n["annualized_return"],
            )
            if spark_1y:
                st.plotly_chart(
                    render_sparkline_figure(spark_1y, positive=(n["return_1y"] or 0) >= 0),
                    width="stretch",
                    key="spark_nifty_1y",
                    config={"displayModeBar": False},
                )

    st.markdown("<div style='height: 0.5rem'></div>", unsafe_allow_html=True)

    # Trend + Movers layout
    col_left, col_right = st.columns([1.65, 1.0], gap="large")
    with col_left:
        _nifty_trend_fragment(nifty_df)

    with col_right:
        st.subheader("Top Gainers & Losers")
        gainers = (
            equities_df[equities_df["daily_change_pct"] > 0]
            .sort_values("daily_change_pct", ascending=False)
            .head(4)
        )
        losers = (
            equities_df[equities_df["daily_change_pct"] < 0]
            .sort_values("daily_change_pct", ascending=True)
            .head(4)
        )

        st.markdown("**Top Gainers**")
        _render_mover_cards(gainers, "No advancing stocks in this sector today.")
        st.markdown("**Top Losers**")
        _render_mover_cards(losers, "No declining stocks in this sector today.")

    st.markdown("<div style='height: 0.75rem'></div>", unsafe_allow_html=True)
    _sector_heatmap_fragment(equities_df)
