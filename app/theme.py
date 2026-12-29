"""Design system, custom CSS, Plotly dark template, and reusable UI components."""

from __future__ import annotations

import html
from typing import Iterable

import plotly.graph_objects as go
import streamlit as st

COLORS = {
    "bg": "#0B0F1A",
    "surface": "rgba(17, 24, 39, 0.64)",
    "border": "rgba(148, 163, 184, 0.14)",
    "text": "#F1F5F9",
    "muted": "#94A3B8",
    "teal": "#14B8A6",
    "cyan": "#00E5FF",
    "violet": "#8B5CF6",
    "gain": "#22C55E",
    "loss": "#EF4444",
    "warn": "#F59E0B",
    "grid": "rgba(148, 163, 184, 0.08)",
}

SECTOR_PALETTE = [
    "#14B8A6",
    "#8B5CF6",
    "#00E5FF",
    "#3B82F6",
    "#22C55E",
    "#F59E0B",
    "#EC4899",
    "#A855F7",
    "#06B6D4",
    "#84CC16",
    "#FB7185",
    "#38BDF8",
]

GLOSSARY: dict[str, str] = {
    "Sharpe Ratio": "Measures excess return earned per unit of total volatility above the 7% risk-free G-sec rate; higher is better.",
    "Beta": "Measures how sensitively a stock moves compared to the Nifty 50; a beta of 1.2 means ~20% larger swings than the index.",
    "RSI (14)": "Relative Strength Index (0–100) gauges recent momentum; readings above 70 suggest overbought conditions and below 30 suggest oversold.",
    "Max Drawdown": "The largest peak-to-trough percentage drop over the period, showing worst-case historical downside.",
    "Volatility": "Annualized standard deviation of daily returns, capturing how widely prices swing over a typical year.",
    "Golden Cross": "Bullish trend signal triggered when the 50-day Simple Moving Average crosses above the 200-day SMA.",
    "CAGR": "Compound Annual Growth Rate: the smoothed annual return rate over the full holding period.",
}


def inject_global_css() -> None:
    """Inject modern glassmorphism dark theme, fonts, animations, and responsive layout CSS."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&display=swap');

        :root {
            --bg-primary: #0B0F1A;
            --surface-glass: rgba(17, 24, 39, 0.62);
            --border-glass: rgba(148, 163, 184, 0.14);
            --accent-grad: linear-gradient(135deg, #00E5FF 0%, #14B8A6 45%, #8B5CF6 100%);
            --text-primary: #F1F5F9;
            --text-muted: #94A3B8;
            --gain: #22C55E;
            --loss: #EF4444;
        }

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            color: var(--text-primary);
        }

        /* Ambient background glows */
        .stApp {
            background-color: var(--bg-primary);
            background-image:
                radial-gradient(circle at 12% 8%, rgba(20, 184, 166, 0.12) 0%, transparent 34%),
                radial-gradient(circle at 88% 12%, rgba(139, 92, 246, 0.13) 0%, transparent 36%),
                radial-gradient(circle at 50% 95%, rgba(0, 229, 255, 0.06) 0%, transparent 40%);
        }

        /* Hide only MainMenu, footer, and deploy button; keep header & sidebar controls visible */
        #MainMenu, footer, .stDeployButton {
            visibility: hidden;
            height: 0;
        }
        [data-testid="stHeader"] {
            background: transparent;
        }

        /* Sidebar and expand/collapse controls */
        [data-testid="stSidebar"] {
            background: rgba(11, 15, 26, 0.92);
            backdrop-filter: blur(16px);
            border-right: 1px solid rgba(148, 163, 184, 0.14);
        }
        [data-testid="stSidebarCollapsedControl"],
        [data-testid="collapsedControl"],
        [data-testid="stExpandSidebarButton"] {
            visibility: visible !important;
            opacity: 1 !important;
            color: #F1F5F9 !important;
            background: rgba(17, 24, 39, 0.78);
            border: 1px solid rgba(148, 163, 184, 0.22);
            border-radius: 10px;
        }
        [data-testid="stSidebarCollapsedControl"] svg,
        [data-testid="collapsedControl"] svg,
        [data-testid="stExpandSidebarButton"] svg {
            fill: #F1F5F9 !important;
            color: #F1F5F9 !important;
        }

        /* Main container spacing */
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
            max-width: 1440px;
            animation: fadeSlideIn 0.45s cubic-bezier(0.16, 1, 0.3, 1);
        }

        @keyframes fadeSlideIn {
            from { opacity: 0; transform: translateY(8px); }
            to { opacity: 1; transform: translateY(0); }
        }

        @keyframes countReveal {
            from { opacity: 0; transform: translateY(6px) scale(0.98); filter: blur(3px); }
            to { opacity: 1; transform: translateY(0) scale(1); filter: blur(0); }
        }

        /* Brand & headers */
        .brand-badge {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 6px 12px;
            border-radius: 999px;
            background: rgba(20, 184, 166, 0.10);
            border: 1px solid rgba(20, 184, 166, 0.28);
            font-size: 0.72rem;
            font-weight: 600;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            color: #5EEAD4;
            margin-bottom: 0.5rem;
        }

        .hero-title {
            font-size: clamp(1.55rem, 2.6vw, 2.25rem);
            font-weight: 700;
            letter-spacing: -0.025em;
            margin: 0 0 0.25rem 0;
            line-height: 1.18;
        }

        .gradient-text {
            background: var(--accent-grad);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }

        .hero-subtitle {
            color: var(--text-muted);
            font-size: 0.94rem;
            margin: 0 0 1.25rem 0;
        }

        /* Glassmorphism cards */
        .glass-card {
            background: var(--surface-glass);
            backdrop-filter: blur(14px);
            -webkit-backdrop-filter: blur(14px);
            border: 1px solid var(--border-glass);
            border-radius: 16px;
            padding: 1.05rem 1.15rem;
            min-height: 118px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.28);
            transition: transform 0.22s ease, border-color 0.22s ease, box-shadow 0.22s ease;
            margin-bottom: 0.75rem;
        }
        .glass-card:hover {
            transform: translateY(-3px);
            border-color: rgba(20, 184, 166, 0.35);
            box-shadow: 0 16px 38px rgba(0, 0, 0, 0.38);
        }

        .kpi-label {
            font-size: 0.78rem;
            font-weight: 500;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 0.35rem;
        }
        .kpi-value {
            font-family: 'JetBrains Mono', monospace;
            font-variant-numeric: tabular-nums;
            font-size: clamp(1.15rem, 1.8vw, 1.65rem);
            font-weight: 700;
            color: var(--text-primary);
            line-height: 1.18;
            animation: countReveal 0.55s cubic-bezier(0.16, 1, 0.3, 1);
        }
        .kpi-value-compact {
            font-size: clamp(0.92rem, 1.25vw, 1.18rem);
            white-space: nowrap;
        }
        .kpi-sub {
            font-family: 'JetBrains Mono', monospace;
            font-variant-numeric: tabular-nums;
            font-size: 0.82rem;
            font-weight: 600;
            margin-top: 0.4rem;
        }

        .mono {
            font-family: 'JetBrains Mono', monospace;
            font-variant-numeric: tabular-nums;
        }

        .gain-text { color: var(--gain); }
        .loss-text { color: var(--loss); }
        .muted-text { color: var(--text-muted); }

        /* Compact mover row cards */
        .mover-card {
            background: rgba(17, 24, 39, 0.55);
            border: 1px solid rgba(148, 163, 184, 0.12);
            border-radius: 14px;
            padding: 0.75rem 0.95rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 0.55rem;
            transition: transform 0.18s ease, border-color 0.18s ease;
        }
        .mover-card:hover {
            transform: translateY(-2px);
            border-color: rgba(139, 92, 246, 0.38);
        }
        .mover-ticker {
            font-family: 'JetBrains Mono', monospace;
            font-weight: 700;
            font-size: 0.92rem;
            color: #F8FAFC;
        }
        .mover-company {
            font-size: 0.76rem;
            color: var(--text-muted);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            max-width: 190px;
        }
        .mover-price {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.84rem;
            color: #CBD5E1;
            text-align: right;
        }
        .mover-delta {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.86rem;
            font-weight: 700;
            text-align: right;
        }

        /* Status pills */
        .badge {
            display: inline-block;
            padding: 2px 10px;
            border-radius: 999px;
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.74rem;
            font-weight: 600;
            letter-spacing: 0.04em;
        }
        .badge-pass {
            background: rgba(34, 197, 94, 0.14);
            color: #4ADE80;
            border: 1px solid rgba(34, 197, 94, 0.35);
        }
        .badge-warn {
            background: rgba(245, 158, 11, 0.14);
            color: #FBBF24;
            border: 1px solid rgba(245, 158, 11, 0.35);
        }
        .badge-fail {
            background: rgba(239, 68, 68, 0.16);
            color: #F87171;
            border: 1px solid rgba(239, 68, 68, 0.38);
        }

        .chart-caption {
            color: var(--text-muted);
            font-size: 0.81rem;
            margin-top: -0.35rem;
            margin-bottom: 1rem;
            padding-left: 0.25rem;
        }

        .app-footer {
            margin-top: 2.5rem;
            padding-top: 1rem;
            border-top: 1px solid rgba(148, 163, 184, 0.12);
            color: var(--text-muted);
            font-size: 0.80rem;
            display: flex;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 0.5rem;
        }

        /* Segmented / radio pill tweaks */
        div[data-testid="stHorizontalBlock"] {
            gap: 0.9rem;
        }
        [data-testid="stPopover"] button {
            white-space: nowrap !important;
            min-width: max-content !important;
        }
        .stTabs [data-baseweb="tab-list"] {
            gap: 8px;
        }
        .stTabs [data-baseweb="tab"] {
            border-radius: 10px;
            padding: 6px 14px;
            background: rgba(17, 24, 39, 0.5);
        }
        .stTabs [aria-selected="true"] {
            background: rgba(20, 184, 166, 0.18) !important;
            border-bottom-color: #14B8A6 !important;
        }

        @media (max-width: 1024px) {
            div[data-testid="stHorizontalBlock"] {
                flex-wrap: wrap !important;
            }
            div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
                min-width: 210px !important;
                flex: 1 1 210px !important;
            }
        }

        @media (max-width: 768px) {
            .block-container {
                padding-top: 2.6rem;
                padding-left: 0.9rem;
                padding-right: 0.9rem;
            }
            .glass-card {
                min-height: auto;
                padding: 0.85rem 0.95rem;
            }
            .kpi-value-compact {
                white-space: normal;
            }
            .mover-company {
                max-width: 44vw;
            }
            div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
                min-width: 100% !important;
                flex: 1 1 100% !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def format_pct(value: float | None, show_sign: bool = True, decimals: int = 2) -> str:
    """Format decimal fraction (e.g. 0.1234) as percentage with Indian market arrow."""
    if value is None:
        return "N/A"
    pct = value * 100.0
    if not show_sign:
        return f"{pct:.{decimals}f}%"
    arrow = "▲" if pct >= 0 else "▼"
    sign = "+" if pct >= 0 else ""
    return f"{arrow} {sign}{pct:.{decimals}f}%"


def format_inr(value: float | None, decimals: int = 2) -> str:
    """Format a number in Indian Rupee display format."""
    if value is None:
        return "N/A"
    return f"₹{value:,.{decimals}f}"


def delta_class(value: float | None) -> str:
    """Return CSS class name for gain/loss styling."""
    if value is None:
        return "muted-text"
    return "gain-text" if value >= 0 else "loss-text"


def render_page_header(title: str, subtitle: str, badge: str = "NSE Market Lens") -> None:
    """Render consistent glass-styled page hero header."""
    st.markdown(
        f"""
        <div class="brand-badge">{html.escape(badge)}</div>
        <h1 class="hero-title"><span class="gradient-text">{html.escape(title)}</span></h1>
        <p class="hero-subtitle">{html.escape(subtitle)}</p>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str,
    delta_text: str = "",
    delta_val: float | None = None,
    sub_muted: str = "",
    compact_value: bool = False,
) -> None:
    """Render a glassmorphism KPI tile with animated reveal and accessible gain/loss sign."""
    cls = delta_class(delta_val) if delta_text else "muted-text"
    sub_html = (
        f'<div class="kpi-sub {cls}">{html.escape(delta_text)}</div>'
        if delta_text
        else (f'<div class="kpi-sub muted-text">{html.escape(sub_muted)}</div>' if sub_muted else "")
    )
    val_cls = "kpi-value kpi-value-compact" if compact_value else "kpi-value"
    st.markdown(
        f"""
        <div class="glass-card">
            <div class="kpi-label">{html.escape(label)}</div>
            <div class="{val_cls}">{html.escape(value)}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sparkline_figure(values: Iterable[float], positive: bool = True) -> go.Figure:
    """Create a minimal transparent sparkline chart for hero KPI cards."""
    y = list(values)
    color = COLORS["gain"] if positive else COLORS["loss"]
    fill_color = "rgba(34, 197, 94, 0.14)" if positive else "rgba(239, 68, 68, 0.14)"

    fig = go.Figure(
        go.Scatter(
            y=y,
            mode="lines",
            line=dict(color=color, width=2.2, shape="spline"),
            fill="tozeroy",
            fillcolor=fill_color,
            hoverinfo="skip",
        )
    )
    fig.update_layout(
        height=64,
        margin=dict(l=0, r=0, t=4, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(visible=False),
        yaxis=dict(visible=False, range=[min(y) * 0.995, max(y) * 1.005] if y else None),
        showlegend=False,
    )
    return fig


def render_chart_caption(text_str: str) -> None:
    """Render a concise one-line 'What am I looking at?' caption beneath a chart."""
    st.markdown(
        f'<div class="chart-caption"><strong>What am I looking at?</strong> {html.escape(text_str)}</div>',
        unsafe_allow_html=True,
    )


def render_term_help(term: str) -> None:
    """Render a compact ⓘ popover explaining a financial term in plain English."""
    explanation = GLOSSARY.get(term, "")
    if not explanation:
        return
    with st.popover(f"ⓘ {term}"):
        st.markdown(f"**{term}** — {explanation}")


def render_how_to_read(points: list[str]) -> None:
    """Render a consistent collapsible 'How to read this' guide for each page."""
    with st.expander("How to read this", expanded=False):
        st.markdown("\n".join(f"- {point}" for point in points))


def apply_dark_plotly_theme(fig: go.Figure, height: int = 420, title: str | None = None) -> go.Figure:
    """Apply consistent dark glass theme styling to any Plotly figure."""
    fig.update_layout(
        height=height,
        title=dict(
            text=title or "",
            font=dict(family="Inter, sans-serif", size=14, color="#F1F5F9"),
            x=0.01,
            xanchor="left",
            y=0.97,
            yanchor="top",
            yref="container",
        )
        if title
        else None,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color="#CBD5E1", size=12),
        hovermode="x unified",
        hoverlabel=dict(
            bgcolor="rgba(15, 23, 42, 0.94)",
            bordercolor="rgba(20, 184, 166, 0.45)",
            font=dict(family="JetBrains Mono, monospace", size=12, color="#F8FAFC"),
        ),
        margin=dict(l=14, r=14, t=72 if title else 18, b=76),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.15,
            xanchor="left",
            x=0.0,
            entrywidthmode="fraction",
            entrywidth=0.32,
            itemwidth=30,
            bgcolor="rgba(0,0,0,0)",
            font=dict(size=11, color="#CBD5E1"),
        ),
        xaxis=dict(
            automargin=True,
            gridcolor=COLORS["grid"],
            zerolinecolor=COLORS["grid"],
            showline=False,
            tickfont=dict(family="JetBrains Mono, monospace", size=11, color="#94A3B8"),
        ),
        yaxis=dict(
            automargin=True,
            gridcolor=COLORS["grid"],
            zerolinecolor=COLORS["grid"],
            showline=False,
            tickfont=dict(family="JetBrains Mono, monospace", size=11, color="#94A3B8"),
        ),
    )
    return fig


def render_footer() -> None:
    """Render the mandatory educational disclaimer footer."""
    st.markdown(
        """
        <div class="app-footer">
            <span><strong>NSE Market Lens</strong> · Educational project. Not investment advice. Data via yfinance (unofficial).</span>
            <span class="mono">PostgreSQL Star Schema · SQL + pandas · Plotly</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
