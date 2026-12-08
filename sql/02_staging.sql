-- 02_staging.sql: Staging layer with SQL window functions for returns, SMAs, and 30d volatility

CREATE SCHEMA IF NOT EXISTS staging;

CREATE OR REPLACE VIEW staging.stg_prices AS
WITH cleaned AS (
    SELECT
        ticker,
        trade_date,
        open,
        high,
        low,
        close,
        COALESCE(adj_close, close) AS adj_close,
        GREATEST(COALESCE(volume, 0), 0) AS volume,
        LAG(close) OVER (PARTITION BY ticker ORDER BY trade_date) AS prev_close
    FROM raw.raw_prices
    WHERE close IS NOT NULL
      AND close > 0
),
with_returns AS (
    SELECT
        ticker,
        trade_date,
        open,
        high,
        low,
        close,
        adj_close,
        volume,
        CASE
            WHEN prev_close IS NOT NULL AND prev_close > 0
                THEN (close - prev_close) / prev_close
            ELSE NULL
        END AS daily_return
    FROM cleaned
)
SELECT
    ticker,
    trade_date,
    open,
    high,
    low,
    close,
    adj_close,
    volume,
    daily_return,
    CASE
        WHEN COUNT(close) OVER (PARTITION BY ticker ORDER BY trade_date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) = 20
            THEN AVG(close) OVER (PARTITION BY ticker ORDER BY trade_date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW)
        ELSE NULL
    END AS sma_20,
    CASE
        WHEN COUNT(close) OVER (PARTITION BY ticker ORDER BY trade_date ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) = 50
            THEN AVG(close) OVER (PARTITION BY ticker ORDER BY trade_date ROWS BETWEEN 49 PRECEDING AND CURRENT ROW)
        ELSE NULL
    END AS sma_50,
    CASE
        WHEN COUNT(close) OVER (PARTITION BY ticker ORDER BY trade_date ROWS BETWEEN 199 PRECEDING AND CURRENT ROW) = 200
            THEN AVG(close) OVER (PARTITION BY ticker ORDER BY trade_date ROWS BETWEEN 199 PRECEDING AND CURRENT ROW)
        ELSE NULL
    END AS sma_200,
    CASE
        WHEN COUNT(daily_return) OVER (PARTITION BY ticker ORDER BY trade_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW) = 30
            THEN STDDEV_SAMP(daily_return) OVER (PARTITION BY ticker ORDER BY trade_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW) * SQRT(252.0)
        ELSE NULL
    END AS volatility_30d
FROM with_returns;
