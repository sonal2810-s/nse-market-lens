"""Main Streamlit entrypoint for NSE Market Lens."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Ensure project root is importable when launched via `streamlit run app/main.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.data_access import check_database_health, load_performance_summary
from app.pages import (
    compare_stocks,
    data_health,
    market_overview,
    risk_correlation,
    signals_backtest,
    stock_deep_dive,
)
from app.theme import inject_global_css, render_footer


def _render_sidebar_controls(db_ok: bool) -> None:
    """Render sidebar brand identity, sector cross-filter, and About/Disclaimer unconditionally."""
    with st.sidebar:
        st.markdown(
            """
            <div style="padding: 0.25rem 0 0.75rem 0;">
                <div class="brand-badge">Indian Equities</div>
                <div style="font-size:1.3rem; font-weight:700; letter-spacing:-0.02em;">
                    <span class="gradient-text">NSE Market Lens</span>
                </div>
                <div class="muted-text" style="font-size:0.80rem; margin-top:0.2rem;">
                    Nifty 50 Analytics &amp; Signal Explorer
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.divider()

        summary_df = load_performance_summary() if db_ok else None
        sectors = ["All Sectors"]
        if summary_df is not None and not summary_df.empty:
            eq_sectors = sorted(summary_df.loc[~summary_df["is_benchmark"], "sector"].unique().tolist())
            sectors.extend(eq_sectors)

        current_sector = st.session_state.get("global_sector", "All Sectors")
        if current_sector not in sectors:
            current_sector = "All Sectors"

        st.selectbox(
            "Cross-Filter by Sector",
            options=sectors,
            index=sectors.index(current_sector),
            key="global_sector",
            help="Narrows stock selectors, movers, and risk views across pages.",
        )

        if summary_df is not None and not summary_df.empty:
            latest_dt = summary_df["latest_date"].max()
            st.caption(f"Universe: {len(summary_df) - 1} NSE stocks + Nifty 50\nLatest trading day: {latest_dt:%d %b %Y}")
        else:
            st.caption("Universe: 27 NSE stocks + Nifty 50")

        with st.expander("About & Disclaimer", expanded=False):
            st.markdown(
                "**NSE Market Lens** tracks 27 Nifty 50 equities and `^NSEI` using an incremental "
                "`yfinance` → PostgreSQL (raw → staging → marts) → SQL + pandas pipeline.\n\n"
                "- **Risk-free rate**: Fixed at `7.0%` (`RISK_FREE_RATE=0.07`) to approximate the 10Y Indian G-sec yield.\n"
                "- **Data source**: `yfinance` (unofficial Yahoo Finance wrapper; portfolio/educational use only).\n"
                "- **Disclaimer**: Educational project. **Not investment advice.**"
            )


def main() -> None:
    """Configure Streamlit app, theme, database guard, and multi-page navigation."""
    st.set_page_config(
        page_title="NSE Market Lens",
        page_icon="📈",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_global_css()

    pages = [
        st.Page(market_overview.render, title="Market Overview", icon="🌐", default=True, url_path="overview"),
        st.Page(stock_deep_dive.render, title="Stock Deep-Dive", icon="🕯️", url_path="stock-deep-dive"),
        st.Page(compare_stocks.render, title="Compare Stocks", icon="⚖️", url_path="compare"),
        st.Page(risk_correlation.render, title="Risk & Correlation", icon="🛡️", url_path="risk-correlation"),
        st.Page(signals_backtest.render, title="Signals & Backtest", icon="⚡", url_path="signals-backtest"),
        st.Page(data_health.render, title="Data Health", icon="🩺", url_path="data-health"),
    ]
    pg = st.navigation(pages)

    ok, msg = check_database_health()
    _render_sidebar_controls(db_ok=ok)

    if not ok:
        st.error(f"**PostgreSQL Marts Unavailable** — {msg}")
        st.info(
            "Check your `DATABASE_URL` secret / `.env` or run the pipeline:\n\n"
            "```powershell\n.\\scripts\\run.ps1 pipeline\n```"
        )
        render_footer()
        return

    pg.run()
    render_footer()


if __name__ == "__main__":
    main()
