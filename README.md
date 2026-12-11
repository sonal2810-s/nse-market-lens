# NSE Market Lens

An end-to-end Indian equities data pipeline and analytics platform built on **yfinance → Python → PostgreSQL (raw → staging → marts) → SQL + pandas → Streamlit + Plotly**.

Tracks **27 Nifty 50 stocks across 11 equity sectors plus the Nifty 50 benchmark (`^NSEI`)** with 6 years of daily OHLCV history, technical indicators, portfolio risk/correlation analytics, and a Golden Cross strategy backtester.

---

## Architecture

```mermaid
flowchart LR
    YF["Yahoo Finance API (yfinance)"] -->|"Incremental daily OHLCV"| ING["Python Ingestion (ingestion/ingest.py)"]
    ING -->|"Upsert on (ticker, trade_date)"| RAW["PostgreSQL: raw.raw_prices"]
    ING -->|"Audit & DQ checks"| DQ["PostgreSQL: raw.dq_log & ingestion_runs"]
    RAW -->|"SQL LAG & Window SMAs"| STG["PostgreSQL: staging.stg_prices"]
    STG -->|"Star Schema Load"| MART["PostgreSQL: marts (dim_stock, dim_date, fact_daily_price, fact_daily_metrics)"]
    MART -->|"Pandas RSI(14) & Drawdown"| MART
    MART -->|"Risk, Beta, Corr, Sector & Backtest"| ANA["Analytics Layer (analytics/run_analytics.py)"]
    ANA -->|"Analytics Marts"| AMART["PostgreSQL: marts.*_summary & equity_curve"]
    AMART -->|"st.cache_data"| UI["Streamlit App (app/main.py)"]
```

---

## Repository Structure

```text
├── ingestion/
│   ├── config.py          # Typed env config & 28-ticker NSE universe
│   ├── db.py              # SQLAlchemy engine & SQL runner helpers
│   ├── dq.py              # Data quality checks persisted to raw.dq_log
│   └── ingest.py          # Incremental OHLCV ingestion with retries & backoff
├── sql/
│   ├── 01_raw.sql         # raw.raw_prices, raw.ingestion_runs, raw.dq_log
│   ├── 02_staging.sql     # staging.stg_prices view (SQL window returns/SMAs/vol)
│   ├── 03_marts_schema.sql# Star schema DDL (dims + facts)
│   ├── 04_marts_load.sql  # Calendar generation + fact loading
│   └── 05_analytics_marts.sql # Summary, correlation, sector & backtest tables
├── analytics/
│   ├── metrics.py         # Returns, drawdown, Wilder RSI(14), Sharpe, beta
│   ├── backtest.py        # Golden Cross signal detection & lagged backtest
│   ├── build_models.py    # Executes SQL layers + pandas RSI/drawdown backfill
│   ├── run_analytics.py   # Computes and persists Milestone 3 analytics marts
│   ├── validate.py        # Independent pandas reconciliation & gap checks
│   └── findings.py        # Empirical insights & PNG chart generator
├── scripts/
│   ├── apply_sql.py       # Runs sql/01..05 against any target Postgres DB
│   ├── migrate_to_neon.py # Migrates local Postgres -> Neon or reloads via yfinance
│   └── run.ps1            # Windows PowerShell runner script
├── .github/workflows/
│   └── pipeline.yml       # Weekday 10:30 UTC (16:00 IST) CI pipeline
├── app/
│   ├── main.py            # Streamlit entrypoint, sidebar filter & navigation
│   ├── theme.py           # Dark glassmorphism CSS, Plotly template & helpers
│   ├── data_access.py     # Cached PostgreSQL queries (@st.cache_data)
│   └── pages/             # 6 interactive pages (Overview → Data Health)
├── dashboard/             # Reserved for Power BI / BI dashboard exports
├── docs/                  # Architecture & schema documentation
├── tests/                 # Unit tests for ingestion, metrics & backtest
├── docker-compose.yml     # PostgreSQL 16 service configured via .env
├── Makefile               # Common pipeline/app/test targets
├── scripts/run.ps1        # Windows PowerShell runner script
├── requirements.txt
└── .env.example
```

---

## Data Model

### Raw Layer (`raw`)
- `raw.raw_prices` — Daily OHLCV rows with `UNIQUE (ticker, trade_date)` constraint.
- `raw.ingestion_runs` — Run-level status, ticker counts, and rows upserted.
- `raw.dq_log` — Automated data quality audit log (`no_null_closes`, `no_negative_volume`, `no_duplicate_ticker_date`, `single_day_move_gt_20pct`).

### Staging Layer (`staging`)
- `staging.stg_prices` — SQL view computing `daily_return` via `LAG()` and guarded rolling `sma_20`, `sma_50`, `sma_200`, and `volatility_30d` via `AVG(...) OVER (... ROWS BETWEEN ...)` and `STDDEV_SAMP(...) OVER (...)`.

### Marts Layer (`marts` Star Schema & Analytics)
- `marts.dim_stock` — `stock_key`, `ticker`, `company_name`, `sector`, `industry`, `is_benchmark`.
- `marts.dim_date` — `date_key` (`YYYYMMDD`), `date`, `day`, `month`, `quarter`, `year`, `is_trading_day`.
- `marts.fact_daily_price` — `(stock_key, date_key)`, `open`, `high`, `low`, `close`, `adj_close`, `volume`.
- `marts.fact_daily_metrics` — `(stock_key, date_key)`, `daily_return`, `sma_20`, `sma_50`, `sma_200`, `rsi_14` (pandas), `volatility_30d`, `drawdown` (pandas).
- `marts.stock_performance_summary` — Trailing returns, CAGR, annualized volatility, Sharpe ratio ($R_f = 7\%$), max drawdown, beta vs `^NSEI`, 52W high/low.
- `marts.sector_performance` — Sector-level averages across tracked equities.
- `marts.stock_correlation_matrix` — Pairwise daily return Pearson correlations.
- `marts.golden_cross_signals`, `marts.golden_cross_backtest_summary`, `marts.golden_cross_equity_curve` — Crossover events and base-100 equity curves.

---

## Quickstart

### 1. Configure environment
```bash
cp .env.example .env
# Edit .env if you want custom credentials or RISK_FREE_RATE
```

### 2. Create virtual environment & install dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Start PostgreSQL
Using Docker:
```bash
docker compose up -d
```
Or on Windows with the local portable cluster helper:
```powershell
.\scripts\run.ps1 pg-start
```

### 4. Run the end-to-end pipeline
```powershell
# Runs ingestion -> SQL modeling + RSI/drawdown backfill -> analytics marts
.\scripts\run.ps1 pipeline
```
Or run individual stages:
```powershell
python -m ingestion.ingest
python -m analytics.build_models
python -m analytics.run_analytics
```

### 5. Launch the Streamlit web app
```powershell
.\scripts\run.ps1 app
# Or: streamlit run app/main.py
```

### 6. Run tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Empirical Findings

Generated directly from Neon PostgreSQL marts via [`analytics/findings.py`](analytics/findings.py) (full report in [`docs/findings.md`](docs/findings.md) and [`docs/findings.json`](docs/findings.json), covering `2020-12-02` to `2026-12-08` at $R_f = 7.0\%$):

- **Sector Risk-Adjusted Dispersion**: **Telecom** (`n=1`) led at **0.92** Sharpe (**27.93%** CAGR) and **Automobile** (`n=2`) led multi-stock sectors at **0.48** Sharpe (**20.27%** CAGR), while **IT** (`n=4`) lagged at **-0.15** Sharpe (**3.44%** CAGR).
- **Banking Co-Movement Under Stress**: Across 5 Nifty 50 banks (`AXISBANK.NS`, `HDFCBANK.NS`, `ICICIBANK.NS`, `KOTAKBANK.NS`, `SBIN.NS`), average pairwise daily return correlation rose from **0.418** in normal regimes (870 days) to **0.571** during Nifty 50 drawdowns `<= -5%` (616 days).
- **Golden Cross vs. Buy & Hold**: The 1-day-lagged `SMA 50 > SMA 200` rule outperformed Buy & Hold on total return in only **4/27** equities (mean **29.2%** vs **74.7%**, invested **65.0%** of days) while achieving shallower max drawdowns in **17/27** equities (mean **-31.4%** vs **-34.6%**).
- **Beta Extremes vs. Nifty 50**: Highest beta was **BAJFINANCE.NS** (**1.30**, **29.35%** volatility); lowest beta was **CIPLA.NS** (**0.41**, **22.81%** volatility).

| Sector Sharpe Ratio | Golden Cross vs Buy & Hold |
|---|---|
| ![Sector Average Sharpe Ratio](docs/images/sector_sharpe.png) | ![Golden Cross vs Buy & Hold](docs/images/golden_cross_vs_buy_hold.png) |

---

## Automation & Deployment

- **Hosted Database (Neon Postgres)**: Uses `DATABASE_URL` (**pooled** `-pooler`) for the Streamlit frontend and `DATABASE_URL_UNPOOLED` (**direct**) for `scripts/apply_sql.py`, `ingestion/ingest.py`, `analytics/build_models.py`, and `analytics/run_analytics.py` with `sslmode=require` (falling back to local Postgres when unset).
- **Scheduled CI ([`.github/workflows/pipeline.yml`](.github/workflows/pipeline.yml))**: Runs Mon–Fri at `10:30 UTC` (`16:00 IST`, after NSE close) plus `workflow_dispatch`. Exits `0` cleanly on market holidays (0 new rows) and fails with exit code `1` on any `FAIL` in `raw.dq_log`.
- **Streamlit Community Cloud**: [`ingestion/config.py`](ingestion/config.py) reads `st.secrets` with `.env` fallback. See [`docs/deployment.md`](docs/deployment.md) for step-by-step setup.

---

## Screenshots

| Market Overview | Stock Deep-Dive |
|---|---|
| ![Market Overview](docs/screenshots/market_overview.png) *(Placeholder — capture from `http://localhost:8501`)* | ![Stock Deep-Dive](docs/screenshots/stock_deep_dive.png) *(Placeholder)* |

| Risk & Correlation | Signals & Backtest |
|---|---|
| ![Risk & Correlation](docs/screenshots/risk_correlation.png) *(Placeholder)* | ![Signals & Backtest](docs/screenshots/signals_backtest.png) *(Placeholder)* |

---

## Limitations & Disclaimer

- **Unofficial Data Feed (`yfinance`)**: `yfinance` is an unofficial wrapper around Yahoo Finance endpoints. It is suitable for a portfolio/educational project, **not for production trading or financial systems** — corporate action adjustments, rate limits, or upstream changes can occur without SLA.
- **Survivorship Bias**: Evaluates *current* Nifty 50 constituents backfilled over 6 years; historical constituents that exited the index or delisted are excluded.
- **No Transaction Costs or Slippage**: The Golden Cross backtest omits brokerage, STT, GST, stamp duty, SEBI fees, and bid-ask slippage.
- **Look-Ahead & Execution Risk**: Signals observed on day $t$'s close apply to day $t+1$'s return via a 1-day lag, but assume frictionless execution at close prices without circuit-limit gaps.
- **Static Risk-Free Rate Assumption**: `RISK_FREE_RATE` is fixed at `0.07` (7.0% to approximate the 10-year Indian G-sec yield) rather than using a time-varying sovereign yield curve.
- **Not Investment Advice**: Educational project only. Nothing in this repository or dashboard constitutes investment advice.
