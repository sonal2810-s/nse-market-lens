"""Page 6: Data Health — Pipeline run status, coverage stats, and DQ audit table."""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from app.data_access import load_data_health
from app.theme import render_how_to_read, render_kpi_card, render_page_header


def _status_badge_html(status: str) -> str:
    norm = str(status).upper()
    if norm in {"PASS", "SUCCESS"}:
        cls = "badge-pass"
    elif norm in {"WARN", "PARTIAL", "RUNNING"}:
        cls = "badge-warn"
    else:
        cls = "badge-fail"
    return f'<span class="badge {cls}">{html.escape(norm)}</span>'


def render() -> None:
    """Render the Data Health monitoring page."""
    render_page_header(
        "Data Health & Quality",
        "Audit latest ingestion runs, raw database coverage, and automated data quality checks.",
        badge="Pipeline Observability",
    )
    render_how_to_read(
        [
            "**Top KPIs**: Confirm when the pipeline last ran, how many tickers succeeded, and the total date range in `raw.raw_prices`.",
            "**Data Quality Checks**: `PASS` means zero violations; `WARN` flags extreme >20% single-day moves for review; `FAIL` blocks CI runs.",
            "**Recent Ingestion Runs**: Audit log of daily incremental loads (`0 rows` on market holidays or weekends is normal).",
        ]
    )

    with st.spinner("Fetching pipeline telemetry from PostgreSQL..."):
        health = load_data_health()

    runs_df = health["runs"]
    dq_df = health["dq_log"]
    cov_df = health["coverage"]

    latest_run = runs_df.iloc[0] if not runs_df.empty else None
    cov = cov_df.iloc[0] if not cov_df.empty else None

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        run_time = (
            pd.to_datetime(latest_run["started_at"]).strftime("%d %b %Y %H:%M")
            if latest_run is not None
            else "N/A"
        )
        run_status = str(latest_run["status"]) if latest_run is not None else "UNKNOWN"
        render_kpi_card("Latest Run", run_time, sub_muted=f"Status: {run_status}", compact_value=True)
    with c2:
        upserted = int(latest_run["rows_upserted"]) if latest_run is not None else 0
        succeeded = int(latest_run["tickers_succeeded"]) if latest_run is not None else 0
        attempted = int(latest_run["tickers_attempted"]) if latest_run is not None else 0
        render_kpi_card(
            "Latest Run Loaded",
            f"{upserted:,} rows",
            sub_muted=f"{succeeded}/{attempted} tickers succeeded",
            compact_value=True,
        )
    with c3:
        total_rows = int(cov["total_price_rows"]) if cov is not None else 0
        total_tickers = int(cov["total_tickers"]) if cov is not None else 0
        render_kpi_card(
            "Raw Warehouse Size",
            f"{total_rows:,} rows",
            sub_muted=f"{total_tickers} tracked symbols",
            compact_value=True,
        )
    with c4:
        span = (
            f"{cov['earliest_date']} → {cov['latest_date']}"
            if cov is not None and pd.notna(cov["earliest_date"])
            else "N/A"
        )
        render_kpi_card("Date Coverage", span, sub_muted="Daily OHLCV history", compact_value=True)

    st.subheader("Data Quality Checks (`raw.dq_log`)")
    if dq_df.empty:
        st.info("No data quality checks logged yet.")
    else:
        latest_run_id = dq_df.iloc[0]["run_id"]
        latest_dq = dq_df[dq_df["run_id"] == latest_run_id].copy()

        # Render styled glass cards for latest run DQ badges
        cols = st.columns(min(4, len(latest_dq)))
        for idx, row in enumerate(latest_dq.itertuples(index=False)):
            with cols[idx % len(cols)]:
                st.markdown(
                    f"""
                    <div class="glass-card">
                        <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:6px; margin-bottom:0.45rem;">
                            <span class="mono" style="font-size:0.78rem; font-weight:600; word-break:break-word;">{html.escape(row.check_name)}</span>
                            {_status_badge_html(row.status)}
                        </div>
                        <div class="mono" style="font-size:1.15rem; font-weight:700;">{int(row.failed_rows)} flagged</div>
                        <div class="muted-text" style="font-size:0.78rem; margin-top:0.35rem;">{html.escape(str(row.details))}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        with st.expander("Full DQ Audit History (Last 50 Checks)", expanded=False):
            display_dq = dq_df[["run_timestamp", "check_name", "status", "failed_rows", "ticker", "details"]].copy()
            display_dq["run_timestamp"] = pd.to_datetime(display_dq["run_timestamp"]).dt.strftime("%Y-%m-%d %H:%M:%S")
            st.dataframe(
                display_dq,
                width="stretch",
                hide_index=True,
                column_config={
                    "check_name": st.column_config.TextColumn("Check", pinned=True, width="medium"),
                    "status": st.column_config.TextColumn("Status", width="small"),
                },
            )

    st.subheader("Recent Ingestion Runs (`raw.ingestion_runs`)")
    if runs_df.empty:
        st.info("No ingestion runs recorded yet.")
    else:
        display_runs = runs_df.copy()
        display_runs["started_at"] = pd.to_datetime(display_runs["started_at"]).dt.strftime("%Y-%m-%d %H:%M:%S")
        display_runs["finished_at"] = pd.to_datetime(display_runs["finished_at"]).dt.strftime("%Y-%m-%d %H:%M:%S")
        st.dataframe(
            display_runs[
                [
                    "started_at",
                    "status",
                    "tickers_succeeded",
                    "tickers_failed",
                    "rows_upserted",
                    "notes",
                    "run_id",
                ]
            ],
            width="stretch",
            hide_index=True,
            column_config={
                "started_at": st.column_config.TextColumn("Started", pinned=True, width="medium"),
                "status": st.column_config.TextColumn("Status", width="small"),
            },
        )
        st.caption("Tip: Swipe or scroll horizontally to view all columns on narrow screens.")
