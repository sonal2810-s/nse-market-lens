"""Page 2: Stock Deep-Dive — Candlestick/Line chart, SMA overlays, Volume, RSI, and Risk KPIs."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from app.data_access import load_performance_summary, load_price_and_metrics
from app.theme import (
    COLORS,
    apply_dark_plotly_theme,
    format_inr,
    format_pct,
    render_chart_caption,
    render_how_to_read,
    render_kpi_card,
    render_page_header,
    render_term_help,
)


@st.fragment
def _deep_dive_chart_fragment(ticker: str, company: str, df: pd.DataFrame) -> None:
    if df.empty:
        st.info(f"No historical price records found for {ticker}.")
        return

    min_dt = df["trade_date"].min().date()
    max_dt = df["trade_date"].max().date()
    default_start = max(min_dt, (df["trade_date"].max() - pd.Timedelta(days=365)).date())

    ctrl1, ctrl2, ctrl3 = st.columns([1.2, 1.2, 2.2])
    with ctrl1:
        chart_type = st.radio(
            "Chart Style",
            ["Candlestick", "Line"],
            horizontal=True,
            key="deep_dive_chart_type",
        )
    with ctrl2:
        selected_smas = st.multiselect(
            "Moving Averages",
            options=["SMA 20", "SMA 50", "SMA 200"],
            default=["SMA 20", "SMA 50", "SMA 200"],
            key="dd_smas",
        )
        show_20 = "SMA 20" in selected_smas
        show_50 = "SMA 50" in selected_smas
        show_200 = "SMA 200" in selected_smas
    with ctrl3:
        date_range = st.slider(
            "Date Window",
            min_value=min_dt,
            max_value=max_dt,
            value=(default_start, max_dt),
            format="DD MMM YYYY",
            key=f"dd_slider_{ticker}",
        )

    mask = (df["trade_date"].dt.date >= date_range[0]) & (df["trade_date"].dt.date <= date_range[1])
    view = df.loc[mask].copy()
    if view.empty:
        st.info("No trading days inside the chosen date window.")
        return

    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.56, 0.20, 0.24],
    )

    if chart_type == "Candlestick":
        fig.add_trace(
            go.Candlestick(
                x=view["trade_date"],
                open=view["open"],
                high=view["high"],
                low=view["low"],
                close=view["close"],
                name=ticker,
                increasing_line_color=COLORS["gain"],
                decreasing_line_color=COLORS["loss"],
                increasing_fillcolor="rgba(34, 197, 94, 0.72)",
                decreasing_fillcolor="rgba(239, 68, 68, 0.72)",
            ),
            row=1,
            col=1,
        )
    else:
        fig.add_trace(
            go.Scatter(
                x=view["trade_date"],
                y=view["close"],
                name="Close",
                mode="lines",
                line=dict(color=COLORS["cyan"], width=2.2),
                fill="tozeroy",
                fillcolor="rgba(0, 229, 255, 0.08)",
            ),
            row=1,
            col=1,
        )

    if show_20:
        fig.add_trace(
            go.Scatter(
                x=view["trade_date"],
                y=view["sma_20"],
                name="SMA 20",
                mode="lines",
                line=dict(color="#FBBF24", width=1.4),
            ),
            row=1,
            col=1,
        )
    if show_50:
        fig.add_trace(
            go.Scatter(
                x=view["trade_date"],
                y=view["sma_50"],
                name="SMA 50",
                mode="lines",
                line=dict(color=COLORS["teal"], width=1.6),
            ),
            row=1,
            col=1,
        )
    if show_200:
        fig.add_trace(
            go.Scatter(
                x=view["trade_date"],
                y=view["sma_200"],
                name="SMA 200",
                mode="lines",
                line=dict(color=COLORS["violet"], width=1.8),
            ),
            row=1,
            col=1,
        )

    # Volume bars colored by daily direction
    up_day = view["close"] >= view["open"].fillna(view["close"])
    vol_colors = [
        "rgba(34, 197, 94, 0.60)" if is_up else "rgba(239, 68, 68, 0.60)"
        for is_up in up_day
    ]
    fig.add_trace(
        go.Bar(
            x=view["trade_date"],
            y=view["volume"],
            name="Volume",
            marker_color=vol_colors,
            showlegend=False,
        ),
        row=2,
        col=1,
    )

    # RSI(14) with 70 / 30 bands
    fig.add_trace(
        go.Scatter(
            x=view["trade_date"],
            y=view["rsi_14"],
            name="RSI (14)",
            mode="lines",
            line=dict(color="#A78BFA", width=1.9),
        ),
        row=3,
        col=1,
    )
    fig.add_hrect(y0=70, y1=100, fillcolor="rgba(239, 68, 68, 0.08)", line_width=0, row=3, col=1)
    fig.add_hrect(y0=0, y1=30, fillcolor="rgba(34, 197, 94, 0.08)", line_width=0, row=3, col=1)
    fig.add_hline(y=70, line_dash="dot", line_color="rgba(239, 68, 68, 0.5)", line_width=1, row=3, col=1)
    fig.add_hline(y=30, line_dash="dot", line_color="rgba(34, 197, 94, 0.5)", line_width=1, row=3, col=1)

    chart_title = (
        f"{company} ({ticker})<br>"
        "<span style='font-size:12px;color:#94A3B8'>Price, Volume &amp; Momentum</span>"
    )
    apply_dark_plotly_theme(fig, height=710, title=chart_title)
    fig.update_layout(xaxis_rangeslider_visible=False)
    fig.update_yaxes(title_text="Price (₹)", row=1, col=1)
    fig.update_yaxes(title_text="Volume", row=2, col=1)
    fig.update_yaxes(title_text="RSI", range=[0, 100], row=3, col=1)
    fig.update_xaxes(gridcolor=COLORS["grid"])

    st.plotly_chart(fig, width="stretch", key="deep_dive_subplots", config={"displayModeBar": False})
    render_chart_caption(
        f"Linked daily price ({chart_type.lower()}) with selected SMAs, traded volume, and 14-day RSI overbought (>70) / oversold (<30) zones."
    )


def render() -> None:
    """Render the Stock Deep-Dive page."""
    render_page_header(
        "Stock Deep-Dive",
        "Inspect price action, moving averages, volume surges, RSI momentum, and full-period risk metrics.",
        badge="Technical & Risk Profile",
    )
    render_how_to_read(
        [
            "**Key Metrics**: Full-history annualized return, volatility, Sharpe ratio (above 7% Rf), beta vs Nifty 50, and worst historical drawdown.",
            "**Price & SMAs**: Toggle Candlestick vs Line and overlay 20/50/200-day moving averages to spot trend direction.",
            "**Volume & RSI (14)**: Volume bars are green on up-days and red on down-days; RSI above 70 signals overbought and below 30 signals oversold.",
        ]
    )

    summary_df = load_performance_summary()
    if summary_df.empty:
        st.warning("No stock summary data available.")
        return

    sector_filter = st.session_state.get("global_sector", "All Sectors")
    filtered = summary_df.copy()
    if sector_filter != "All Sectors":
        filtered = filtered[(filtered["sector"] == sector_filter) | (filtered["is_benchmark"])]

    options = filtered["ticker"].tolist()
    labels = {
        r.ticker: f"{r.ticker} — {r.company_name} ({r.sector})"
        for r in filtered.itertuples(index=False)
    }

    default_ticker = st.session_state.get("deep_dive_ticker", "RELIANCE.NS")
    if default_ticker not in options and options:
        default_ticker = options[0]

    selected_ticker = st.selectbox(
        "Select Stock or Index",
        options=options,
        index=options.index(default_ticker) if default_ticker in options else 0,
        format_func=lambda t: labels.get(t, t),
        key="deep_dive_ticker",
    )

    meta = filtered[filtered["ticker"] == selected_ticker].iloc[0]
    with st.spinner(f"Loading {selected_ticker} time series..."):
        ts_df = load_price_and_metrics(selected_ticker)

    # Metrics Panel in a 2x3 grid so KPIs stay readable on laptop and narrow screens
    st.subheader("Key Metrics")
    r1_1, r1_2, r1_3 = st.columns(3)
    with r1_1:
        render_kpi_card(
            "Latest Close",
            format_inr(meta["latest_close"]),
            delta_text=format_pct(meta["daily_change_pct"]),
            delta_val=meta["daily_change_pct"],
        )
    with r1_2:
        render_kpi_card(
            "Ann. Return",
            format_pct(meta["annualized_return"]),
            delta_text=f"1Y: {format_pct(meta['return_1y'])}",
            delta_val=meta["return_1y"],
        )
    with r1_3:
        render_kpi_card(
            "Ann. Volatility",
            format_pct(meta["annualized_volatility"], show_sign=False),
            sub_muted="Annualized σ",
        )

    r2_1, r2_2, r2_3 = st.columns(3)
    with r2_1:
        sharpe_txt = f"{meta['sharpe_ratio']:.2f}" if pd.notna(meta["sharpe_ratio"]) else "N/A"
        render_kpi_card(
            "Sharpe Ratio",
            sharpe_txt,
            sub_muted=f"Rf = {meta['risk_free_rate'] * 100:.1f}%",
        )
    with r2_2:
        beta_txt = f"{meta['beta_vs_nifty']:.2f}" if pd.notna(meta["beta_vs_nifty"]) else "N/A"
        render_kpi_card(
            "Beta vs Nifty",
            beta_txt,
            sub_muted="Market sensitivity",
        )
    with r2_3:
        render_kpi_card(
            "Max Drawdown",
            format_pct(meta["max_drawdown"]),
            sub_muted=f"52W: {meta['low_52w']:,.0f}–{meta['high_52w']:,.0f}",
        )

    hcols = st.columns([1.3, 1.1, 1.2, 1.4, 1.1])
    with hcols[0]:
        render_term_help("Sharpe Ratio")
    with hcols[1]:
        render_term_help("Beta")
    with hcols[2]:
        render_term_help("Volatility")
    with hcols[3]:
        render_term_help("Max Drawdown")
    with hcols[4]:
        render_term_help("RSI (14)")

    st.markdown("<div style='height: 0.4rem'></div>", unsafe_allow_html=True)
    _deep_dive_chart_fragment(selected_ticker, meta["company_name"], ts_df)
