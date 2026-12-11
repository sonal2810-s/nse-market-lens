"""Compute empirical market findings from PostgreSQL marts and export markdown, JSON, and PNG charts."""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sqlalchemy import text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ingestion.config import BENCHMARK_TICKER, get_settings, redact_database_url
from ingestion.db import create_db_engine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def _avg_off_diagonal_corr(wide_returns: pd.DataFrame) -> tuple[float | None, int]:
    """Return mean pairwise Pearson correlation (excluding self-pairs) and day count."""
    if wide_returns.empty or wide_returns.shape[1] < 2:
        return None, 0
    corr = wide_returns.corr()
    vals = corr.values
    mask = ~np.eye(vals.shape[0], dtype=bool)
    off_diag = vals[mask]
    valid = off_diag[~np.isnan(off_diag)]
    if len(valid) == 0:
        return None, len(wide_returns)
    return float(np.mean(valid)), int(len(wide_returns))


def _save_sector_sharpe_chart(sector_df: pd.DataFrame, out_path: Path) -> None:
    """Render a dark-themed horizontal bar chart of sector average Sharpe ratios."""
    ordered = sector_df.sort_values("avg_sharpe_ratio", ascending=True).copy()
    labels = [f"{r.sector} (n={int(r.stock_count)})" for r in ordered.itertuples(index=False)]
    values = ordered["avg_sharpe_ratio"].astype(float).tolist()
    colors = ["#14B8A6" if v >= 0 else "#EF4444" for v in values]

    fig, ax = plt.subplots(figsize=(9.5, 5.2), dpi=160)
    fig.patch.set_facecolor("#0B0F1A")
    ax.set_facecolor("#111827")

    bars = ax.barh(labels, values, color=colors, edgecolor="#1E293B", height=0.62)
    ax.axvline(0.0, color="#94A3B8", linestyle="--", linewidth=1.0, alpha=0.6)
    ax.grid(axis="x", color="#334155", alpha=0.35, linestyle=":")
    ax.set_axisbelow(True)

    for bar, val in zip(bars, values):
        offset = 0.02 if val >= 0 else -0.02
        ha = "left" if val >= 0 else "right"
        ax.text(
            val + offset,
            bar.get_y() + bar.get_height() / 2,
            f"{val:+.2f}",
            va="center",
            ha=ha,
            color="#F1F5F9",
            fontsize=8.5,
            fontweight="bold",
        )

    ax.set_title("NSE Sector Average Sharpe Ratio (Rf = 7.0%)", color="#F8FAFC", fontsize=12.5, fontweight="bold", pad=12)
    ax.set_xlabel("Average Sharpe Ratio", color="#CBD5E1", fontsize=10)
    ax.tick_params(colors="#CBD5E1", labelsize=9)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("bottom", "left"):
        ax.spines[spine].set_color("#334155")

    x_min, x_max = min(values), max(values)
    ax.set_xlim(min(-0.35, x_min - 0.18), max(1.1, x_max + 0.18))
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, facecolor=fig.get_facecolor())
    plt.close(fig)


def _save_backtest_comparison_chart(bt_df: pd.DataFrame, out_path: Path) -> None:
    """Render a dark-themed scatter comparing Golden Cross vs Buy-and-Hold total returns."""
    equities = bt_df[bt_df["ticker"] != BENCHMARK_TICKER].copy()
    x = equities["buy_hold_total_return"] * 100.0
    y = equities["strategy_total_return"] * 100.0
    outperformed = y > x

    fig, ax = plt.subplots(figsize=(8.6, 5.4), dpi=160)
    fig.patch.set_facecolor("#0B0F1A")
    ax.set_facecolor("#111827")

    ax.scatter(
        x[outperformed],
        y[outperformed],
        color="#22C55E",
        s=75,
        alpha=0.9,
        edgecolors="#F8FAFC",
        linewidths=0.7,
        label=f"Golden Cross > Buy & Hold ({int(outperformed.sum())})",
    )
    ax.scatter(
        x[~outperformed],
        y[~outperformed],
        color="#8B5CF6",
        s=75,
        alpha=0.88,
        edgecolors="#F8FAFC",
        linewidths=0.7,
        label=f"Buy & Hold > Golden Cross ({int((~outperformed).sum())})",
    )

    lim_min = min(float(x.min()), float(y.min()), -20.0) - 15.0
    lim_max = max(float(x.max()), float(y.max()), 100.0) + 20.0
    ax.plot([lim_min, lim_max], [lim_min, lim_max], color="#14B8A6", linestyle="--", linewidth=1.3, label="Parity (y = x)")

    for row in equities.itertuples(index=False):
        bh_pct = row.buy_hold_total_return * 100.0
        st_pct = row.strategy_total_return * 100.0
        if bh_pct > 220 or st_pct > 110 or st_pct > bh_pct:
            ax.annotate(
                row.ticker.replace(".NS", ""),
                (bh_pct, st_pct),
                textcoords="offset points",
                xytext=(5, 4),
                fontsize=7.5,
                color="#E2E8F0",
            )

    ax.set_xlim(lim_min, lim_max)
    ax.set_ylim(lim_min, lim_max)
    ax.grid(color="#334155", alpha=0.35, linestyle=":")
    ax.set_axisbelow(True)
    ax.set_title("Golden Cross Strategy vs Buy & Hold Total Return (%)", color="#F8FAFC", fontsize=12.5, fontweight="bold", pad=12)
    ax.set_xlabel("Buy & Hold Total Return (%)", color="#CBD5E1", fontsize=10)
    ax.set_ylabel("Golden Cross Total Return (%)", color="#CBD5E1", fontsize=10)
    ax.tick_params(colors="#CBD5E1", labelsize=9)
    ax.legend(facecolor="#0F172A", edgecolor="#334155", labelcolor="#F1F5F9", fontsize=9)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("bottom", "left"):
        ax.spines[spine].set_color("#334155")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, facecolor=fig.get_facecolor())
    plt.close(fig)


def compute_and_export_findings() -> dict[str, Any]:
    """Compute empirical findings from Neon/PostgreSQL marts and write markdown, JSON, and PNGs."""
    cfg = get_settings()
    logger.info("Computing findings from %s", redact_database_url(cfg.direct_database_url))
    engine = create_db_engine(cfg, direct=True)

    summary_df = pd.read_sql("SELECT * FROM marts.stock_performance_summary", engine)
    sector_df = pd.read_sql("SELECT * FROM marts.sector_performance", engine)
    bt_df = pd.read_sql("SELECT * FROM marts.golden_cross_backtest_summary", engine)

    daily_df = pd.read_sql(
        text("""
        SELECT
            ds.ticker,
            ds.industry,
            dd.date AS trade_date,
            fm.daily_return,
            fm.drawdown
        FROM marts.fact_daily_metrics fm
        JOIN marts.dim_stock ds ON ds.stock_key = fm.stock_key
        JOIN marts.dim_date dd ON dd.date_key = fm.date_key
        WHERE ds.ticker = :bench OR ds.industry ILIKE '%Bank%'
        ORDER BY dd.date, ds.ticker
        """),
        engine,
        params={"bench": BENCHMARK_TICKER},
    )

    equities = summary_df[~summary_df["is_benchmark"]].copy()
    date_min = pd.read_sql("SELECT MIN(date) AS min_dt, MAX(date) AS max_dt FROM marts.dim_date WHERE is_trading_day", engine).iloc[0]

    # 1. Best & worst sector by Sharpe
    sec_sorted = sector_df.sort_values("avg_sharpe_ratio", ascending=False).reset_index(drop=True)
    best_sector = sec_sorted.iloc[0]
    worst_sector = sec_sorted.iloc[-1]

    # Multi-stock sectors (n >= 2) for added context
    multi_sec = sec_sorted[sec_sorted["stock_count"] >= 2]
    best_multi_sector = multi_sec.iloc[0] if not multi_sec.empty else best_sector

    # 2. Banking-stock correlation in drawdowns vs normal periods
    bench_dd = daily_df[daily_df["ticker"] == BENCHMARK_TICKER][["trade_date", "drawdown"]].rename(
        columns={"drawdown": "nifty_drawdown"}
    )
    bank_rets = daily_df[daily_df["ticker"] != BENCHMARK_TICKER].pivot(
        index="trade_date", columns="ticker", values="daily_return"
    )
    bank_with_regime = bank_rets.join(bench_dd.set_index("trade_date"), how="inner").dropna(subset=["nifty_drawdown"])
    dd_threshold = -0.05
    drawdown_days = bank_with_regime[bank_with_regime["nifty_drawdown"] <= dd_threshold].drop(columns=["nifty_drawdown"])
    normal_days = bank_with_regime[bank_with_regime["nifty_drawdown"] > dd_threshold].drop(columns=["nifty_drawdown"])

    corr_dd, n_dd_days = _avg_off_diagonal_corr(drawdown_days)
    corr_norm, n_norm_days = _avg_off_diagonal_corr(normal_days)

    # 3. Golden Cross vs Buy & Hold
    bt_eq = bt_df[bt_df["ticker"] != BENCHMARK_TICKER].copy()
    outperform_ret = int((bt_eq["strategy_total_return"] > bt_eq["buy_hold_total_return"]).sum())
    lower_dd_count = int((bt_eq["strategy_max_drawdown"] > bt_eq["buy_hold_max_drawdown"]).sum())
    avg_strat_ret = float(bt_eq["strategy_total_return"].mean())
    avg_bh_ret = float(bt_eq["buy_hold_total_return"].mean())
    avg_strat_dd = float(bt_eq["strategy_max_drawdown"].mean())
    avg_bh_dd = float(bt_eq["buy_hold_max_drawdown"].mean())
    avg_time_in_mkt = float(bt_eq["pct_time_in_market"].mean())

    # 4. Highest & lowest beta vs Nifty 50
    beta_sorted = equities.dropna(subset=["beta_vs_nifty"]).sort_values("beta_vs_nifty", ascending=False).reset_index(drop=True)
    highest_beta = beta_sorted.iloc[0]
    lowest_beta = beta_sorted.iloc[-1]

    # Save charts
    img_dir = PROJECT_ROOT / "docs" / "images"
    sector_chart_path = img_dir / "sector_sharpe.png"
    backtest_chart_path = img_dir / "golden_cross_vs_buy_hold.png"
    _save_sector_sharpe_chart(sector_df, sector_chart_path)
    _save_backtest_comparison_chart(bt_df, backtest_chart_path)

    findings_payload: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "date_range": {"start": str(date_min["min_dt"]), "end": str(date_min["max_dt"])},
        "risk_free_rate": cfg.risk_free_rate,
        "universe_equities": int(len(equities)),
        "sector_sharpe": {
            "best_overall": {
                "sector": str(best_sector["sector"]),
                "stock_count": int(best_sector["stock_count"]),
                "avg_sharpe": round(float(best_sector["avg_sharpe_ratio"]), 4),
                "avg_cagr": round(float(best_sector["avg_annualized_return"]), 4),
            },
            "best_multi_stock": {
                "sector": str(best_multi_sector["sector"]),
                "stock_count": int(best_multi_sector["stock_count"]),
                "avg_sharpe": round(float(best_multi_sector["avg_sharpe_ratio"]), 4),
                "avg_cagr": round(float(best_multi_sector["avg_annualized_return"]), 4),
            },
            "worst": {
                "sector": str(worst_sector["sector"]),
                "stock_count": int(worst_sector["stock_count"]),
                "avg_sharpe": round(float(worst_sector["avg_sharpe_ratio"]), 4),
                "avg_cagr": round(float(worst_sector["avg_annualized_return"]), 4),
            },
        },
        "banking_correlation_regimes": {
            "tickers": sorted(list(bank_rets.columns)),
            "nifty_drawdown_threshold": dd_threshold,
            "drawdown_days": n_dd_days,
            "avg_corr_drawdown": round(corr_dd, 4) if corr_dd is not None else None,
            "normal_days": n_norm_days,
            "avg_corr_normal": round(corr_norm, 4) if corr_norm is not None else None,
        },
        "golden_cross_vs_buy_hold": {
            "equities_evaluated": int(len(bt_eq)),
            "outperformed_total_return_count": outperform_ret,
            "shallower_max_drawdown_count": lower_dd_count,
            "mean_strategy_total_return": round(avg_strat_ret, 4),
            "mean_buy_hold_total_return": round(avg_bh_ret, 4),
            "mean_strategy_max_drawdown": round(avg_strat_dd, 4),
            "mean_buy_hold_max_drawdown": round(avg_bh_dd, 4),
            "mean_time_in_market": round(avg_time_in_mkt, 4),
        },
        "beta_extremes": {
            "highest": {
                "ticker": str(highest_beta["ticker"]),
                "sector": str(highest_beta["sector"]),
                "beta": round(float(highest_beta["beta_vs_nifty"]), 4),
                "annualized_volatility": round(float(highest_beta["annualized_volatility"]), 4),
            },
            "lowest": {
                "ticker": str(lowest_beta["ticker"]),
                "sector": str(lowest_beta["sector"]),
                "beta": round(float(lowest_beta["beta_vs_nifty"]), 4),
                "annualized_volatility": round(float(lowest_beta["annualized_volatility"]), 4),
            },
        },
        "charts": [
            "docs/images/sector_sharpe.png",
            "docs/images/golden_cross_vs_buy_hold.png",
        ],
    }

    json_path = PROJECT_ROOT / "docs" / "findings.json"
    json_path.write_text(json.dumps(findings_payload, indent=2), encoding="utf-8")

    md_lines = [
        "# Empirical Market Findings (NSE Market Lens)",
        "",
        f"*Computed directly from PostgreSQL marts covering **{date_min['min_dt']} to {date_min['max_dt']}** across **{len(equities)} Nifty 50 stocks** ($R_f = {cfg.risk_free_rate * 100:.1f}\\%$).*",
        "",
        "## 1. Best & Worst Sectors by Sharpe Ratio",
        (
            f"- **Best overall sector**: **{best_sector['sector']}** (n={int(best_sector['stock_count'])}) "
            f"achieved an average Sharpe ratio of **{best_sector['avg_sharpe_ratio']:.2f}** "
            f"with **{best_sector['avg_annualized_return'] * 100:.2f}%** average CAGR."
        ),
        (
            f"- **Best multi-stock sector (n >= 2)**: **{best_multi_sector['sector']}** (n={int(best_multi_sector['stock_count'])}) "
            f"posted **{best_multi_sector['avg_sharpe_ratio']:.2f}** average Sharpe "
            f"(**{best_multi_sector['avg_annualized_return'] * 100:.2f}%** average CAGR)."
        ),
        (
            f"- **Worst sector**: **{worst_sector['sector']}** (n={int(worst_sector['stock_count'])}) "
            f"posted **{worst_sector['avg_sharpe_ratio']:.2f}** average Sharpe "
            f"(**{worst_sector['avg_annualized_return'] * 100:.2f}%** average CAGR)."
        ),
        "",
        "![Sector Average Sharpe Ratio](images/sector_sharpe.png)",
        "",
        "## 2. Banking-Stock Correlation in Drawdowns vs Normal Regimes",
        f"- **Tracked banks ({len(bank_rets.columns)})**: {', '.join(sorted(bank_rets.columns))}",
        (
            f"- During **Nifty 50 drawdown periods** (`drawdown <= -5%`, {n_dd_days} trading days), "
            f"average pairwise daily return correlation across banking stocks was **{corr_dd:.3f}**."
        ),
        (
            f"- During **normal periods** (`drawdown > -5%`, {n_norm_days} trading days), "
            f"average pairwise correlation was **{corr_norm:.3f}** "
            f"({'higher' if (corr_dd or 0) > (corr_norm or 0) else 'lower'} co-movement during market stress)."
        ),
        "",
        "## 3. Golden Cross (SMA 50 / SMA 200) vs Buy & Hold",
        (
            f"- Across **{len(bt_eq)}** equities, the lagged Golden Cross rule outperformed Buy & Hold on total return "
            f"in only **{outperform_ret}/{len(bt_eq)}** stocks, while achieving a shallower max drawdown in **{lower_dd_count}/{len(bt_eq)}** stocks."
        ),
        (
            f"- **Average Total Return**: **{avg_strat_ret * 100:.1f}%** (Golden Cross, invested **{avg_time_in_mkt * 100:.1f}%** of days) "
            f"vs **{avg_bh_ret * 100:.1f}%** (Buy & Hold)."
        ),
        (
            f"- **Average Max Drawdown**: **{avg_strat_dd * 100:.1f}%** (Golden Cross) vs **{avg_bh_dd * 100:.1f}%** (Buy & Hold). "
            "In a multi-year bull market, lagging trend-following misses early recoveries and underperforms simple holding before even accounting for transaction costs."
        ),
        "",
        "![Golden Cross vs Buy & Hold](images/golden_cross_vs_buy_hold.png)",
        "",
        "## 4. Beta Extremes vs Nifty 50",
        (
            f"- **Highest Beta**: **{highest_beta['ticker']}** ({highest_beta['sector']}) at **{highest_beta['beta_vs_nifty']:.2f}** "
            f"with **{highest_beta['annualized_volatility'] * 100:.2f}%** annualized volatility."
        ),
        (
            f"- **Lowest Beta**: **{lowest_beta['ticker']}** ({lowest_beta['sector']}) at **{lowest_beta['beta_vs_nifty']:.2f}** "
            f"with **{lowest_beta['annualized_volatility'] * 100:.2f}%** annualized volatility."
        ),
        "",
    ]

    md_path = PROJECT_ROOT / "docs" / "findings.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    logger.info("Wrote %s, %s, and 2 PNG charts.", md_path, json_path)
    return findings_payload


if __name__ == "__main__":
    compute_and_export_findings()
