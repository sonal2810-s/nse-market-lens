-- 04_marts_load.sql: Populate dim_date, fact_daily_price, and SQL-derived metrics in fact_daily_metrics

WITH bounds AS (
    SELECT MIN(trade_date) AS min_dt, MAX(trade_date) AS max_dt
    FROM staging.stg_prices
),
calendar AS (
    SELECT gs::date AS cal_date
    FROM bounds,
         generate_series(bounds.min_dt, bounds.max_dt, interval '1 day') AS gs
    WHERE bounds.min_dt IS NOT NULL AND bounds.max_dt IS NOT NULL
),
trading_days AS (
    SELECT DISTINCT trade_date
    FROM staging.stg_prices
)
INSERT INTO marts.dim_date (date_key, date, day, month, quarter, year, is_trading_day)
SELECT
    TO_CHAR(c.cal_date, 'YYYYMMDD')::INTEGER AS date_key,
    c.cal_date AS date,
    EXTRACT(DAY FROM c.cal_date)::SMALLINT AS day,
    EXTRACT(MONTH FROM c.cal_date)::SMALLINT AS month,
    EXTRACT(QUARTER FROM c.cal_date)::SMALLINT AS quarter,
    EXTRACT(YEAR FROM c.cal_date)::SMALLINT AS year,
    (td.trade_date IS NOT NULL) AS is_trading_day
FROM calendar c
LEFT JOIN trading_days td ON td.trade_date = c.cal_date
ON CONFLICT (date_key) DO UPDATE SET
    date = EXCLUDED.date,
    day = EXCLUDED.day,
    month = EXCLUDED.month,
    quarter = EXCLUDED.quarter,
    year = EXCLUDED.year,
    is_trading_day = EXCLUDED.is_trading_day;

INSERT INTO marts.fact_daily_price (stock_key, date_key, open, high, low, close, adj_close, volume)
SELECT
    ds.stock_key,
    dd.date_key,
    sp.open,
    sp.high,
    sp.low,
    sp.close,
    sp.adj_close,
    sp.volume
FROM staging.stg_prices sp
JOIN marts.dim_stock ds ON ds.ticker = sp.ticker
JOIN marts.dim_date dd ON dd.date = sp.trade_date
ON CONFLICT (stock_key, date_key) DO UPDATE SET
    open = EXCLUDED.open,
    high = EXCLUDED.high,
    low = EXCLUDED.low,
    close = EXCLUDED.close,
    adj_close = EXCLUDED.adj_close,
    volume = EXCLUDED.volume;

INSERT INTO marts.fact_daily_metrics (
    stock_key, date_key, daily_return, sma_20, sma_50, sma_200, volatility_30d
)
SELECT
    ds.stock_key,
    dd.date_key,
    sp.daily_return,
    sp.sma_20,
    sp.sma_50,
    sp.sma_200,
    sp.volatility_30d
FROM staging.stg_prices sp
JOIN marts.dim_stock ds ON ds.ticker = sp.ticker
JOIN marts.dim_date dd ON dd.date = sp.trade_date
ON CONFLICT (stock_key, date_key) DO UPDATE SET
    daily_return = EXCLUDED.daily_return,
    sma_20 = EXCLUDED.sma_20,
    sma_50 = EXCLUDED.sma_50,
    sma_200 = EXCLUDED.sma_200,
    volatility_30d = EXCLUDED.volatility_30d;
