# NSE Market Lens — Technical Architecture Notes

## Pipeline Layers

1. **Ingestion (`ingestion/`)**:
   - Reads `MAX(trade_date)` per ticker from `raw.raw_prices` to fetch only new trading days.
   - Retries transient HTTP/rate-limit errors with exponential backoff (`INGEST_MAX_RETRIES`, `INGEST_RETRY_BASE_SECONDS`) and isolates failures per ticker.
   - Runs automated data quality checks (`ingestion/dq.py`) and logs results to `raw.dq_log`.

2. **SQL Warehouse (`sql/`)**:
   - `01_raw.sql`: Raw OHLCV storage and audit tables.
   - `02_staging.sql`: Clean view applying SQL window functions (`LAG`, `AVG OVER ... ROWS BETWEEN`, `STDDEV_SAMP`) with window-size guards so partial SMAs stay `NULL`.
   - `03_marts_schema.sql` & `04_marts_load.sql`: Kimball star schema (`dim_stock`, `dim_date`, `fact_daily_price`, `fact_daily_metrics`).
   - `05_analytics_marts.sql`: Pre-aggregated analytical tables consumed directly by the Streamlit frontend.

3. **Analytics & Backtesting (`analytics/`)**:
   - `build_models.py` executes `02`–`04` SQL scripts and computes Wilder's 14-day RSI and rolling peak-to-trough drawdown in pandas before writing back to `marts.fact_daily_metrics`.
   - `run_analytics.py` computes annualized return/volatility, Sharpe ratio against `RISK_FREE_RATE` (default `0.07`), OLS beta vs `^NSEI`, sector averages, pairwise return correlations, and the Golden Cross (`SMA 50 > SMA 200`) backtest.

4. **Frontend (`app/`)**:
   - Reads strictly from PostgreSQL marts via `@st.cache_data`.
   - Uses `@st.fragment` for instant filter/range/period interactions and `st.session_state` to persist cross-page selections.
