-- 06_powerbi_views.sql: Power BI reporting views in the `bi` schema

CREATE SCHEMA IF NOT EXISTS bi;

CREATE OR REPLACE VIEW bi.vw_dim_stock AS
SELECT
    stock_key,
    ticker,
    REPLACE(ticker, '.NS', '') AS short_ticker,
    company_name,
    sector,
    industry,
    is_benchmark
FROM marts.dim_stock;

CREATE OR REPLACE VIEW bi.vw_dim_date AS
SELECT
    date_key,
    date AS trade_date,
    day,
    month,
    TO_CHAR(date, 'Mon') AS month_name,
    quarter,
    year,
    TO_CHAR(date, 'YYYY-MM') AS year_month,
    is_trading_day
FROM marts.dim_date;

CREATE OR REPLACE VIEW bi.vw_fact_daily_equity AS
SELECT
    fp.stock_key,
    fp.date_key,
    dd.date AS trade_date,
    ds.ticker,
    REPLACE(ds.ticker, '.NS', '') AS short_ticker,
    ds.sector,
    ds.is_benchmark,
    fp.open,
    fp.high,
    fp.low,
    fp.close,
    fp.adj_close,
    fp.volume,
    fm.daily_return,
    fm.sma_20,
    fm.sma_50,
    fm.sma_200,
    fm.rsi_14,
    fm.volatility_30d,
    fm.drawdown
FROM marts.fact_daily_price fp
JOIN marts.dim_stock ds ON ds.stock_key = fp.stock_key
JOIN marts.dim_date dd ON dd.date_key = fp.date_key
LEFT JOIN marts.fact_daily_metrics fm
    ON fm.stock_key = fp.stock_key AND fm.date_key = fp.date_key;

CREATE OR REPLACE VIEW bi.vw_stock_summary AS
SELECT
    stock_key,
    ticker,
    REPLACE(ticker, '.NS', '') AS short_ticker,
    company_name,
    sector,
    is_benchmark,
    latest_date,
    latest_close,
    daily_change_pct,
    return_1m,
    return_6m,
    return_1y,
    return_5y,
    annualized_return,
    annualized_volatility,
    sharpe_ratio,
    max_drawdown,
    beta_vs_nifty,
    high_52w,
    low_52w,
    avg_volume_30d,
    risk_free_rate,
    computed_at
FROM marts.stock_performance_summary;

CREATE OR REPLACE VIEW bi.vw_sector_summary AS
SELECT
    sector,
    stock_count,
    avg_daily_change_pct,
    avg_return_1m,
    avg_return_6m,
    avg_return_1y,
    avg_return_5y,
    avg_annualized_return,
    avg_annualized_volatility,
    avg_sharpe_ratio,
    avg_max_drawdown,
    computed_at
FROM marts.sector_performance;

CREATE OR REPLACE VIEW bi.vw_golden_cross_backtest AS
SELECT
    b.ticker,
    REPLACE(b.ticker, '.NS', '') AS short_ticker,
    ds.company_name,
    ds.sector,
    b.start_date,
    b.end_date,
    b.total_trades,
    b.strategy_total_return,
    b.buy_hold_total_return,
    (b.strategy_total_return - b.buy_hold_total_return) AS strategy_alpha,
    b.strategy_cagr,
    b.buy_hold_cagr,
    b.strategy_max_drawdown,
    b.buy_hold_max_drawdown,
    b.strategy_sharpe,
    b.buy_hold_sharpe,
    b.pct_time_in_market,
    b.computed_at
FROM marts.golden_cross_backtest_summary b
JOIN marts.dim_stock ds ON ds.ticker = b.ticker;

CREATE OR REPLACE VIEW bi.vw_dq_latest AS
WITH latest_run AS (
    SELECT run_id, started_at, status AS run_status, rows_upserted
    FROM raw.ingestion_runs
    ORDER BY started_at DESC
    LIMIT 1
)
SELECT
    dq.run_id::text AS run_id,
    lr.started_at AS run_started_at,
    lr.run_status,
    lr.rows_upserted,
    dq.check_name,
    dq.status AS check_status,
    dq.failed_rows,
    dq.details
FROM raw.dq_log dq
JOIN latest_run lr ON lr.run_id = dq.run_id;
