-- 03_marts_schema.sql: Star schema tables in marts

CREATE SCHEMA IF NOT EXISTS marts;

CREATE TABLE IF NOT EXISTS marts.dim_stock (
    stock_key SERIAL PRIMARY KEY,
    ticker VARCHAR(32) NOT NULL UNIQUE,
    company_name VARCHAR(255) NOT NULL,
    sector VARCHAR(128) NOT NULL,
    industry VARCHAR(128) NOT NULL,
    is_benchmark BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS marts.dim_date (
    date_key INTEGER PRIMARY KEY,
    date DATE NOT NULL UNIQUE,
    day SMALLINT NOT NULL,
    month SMALLINT NOT NULL,
    quarter SMALLINT NOT NULL,
    year SMALLINT NOT NULL,
    is_trading_day BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS marts.fact_daily_price (
    stock_key INTEGER NOT NULL REFERENCES marts.dim_stock(stock_key),
    date_key INTEGER NOT NULL REFERENCES marts.dim_date(date_key),
    open DOUBLE PRECISION,
    high DOUBLE PRECISION,
    low DOUBLE PRECISION,
    close DOUBLE PRECISION NOT NULL,
    adj_close DOUBLE PRECISION,
    volume BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (stock_key, date_key)
);

CREATE INDEX IF NOT EXISTS idx_fact_daily_price_date_key
    ON marts.fact_daily_price (date_key);

CREATE TABLE IF NOT EXISTS marts.fact_daily_metrics (
    stock_key INTEGER NOT NULL REFERENCES marts.dim_stock(stock_key),
    date_key INTEGER NOT NULL REFERENCES marts.dim_date(date_key),
    daily_return DOUBLE PRECISION,
    sma_20 DOUBLE PRECISION,
    sma_50 DOUBLE PRECISION,
    sma_200 DOUBLE PRECISION,
    rsi_14 DOUBLE PRECISION,
    volatility_30d DOUBLE PRECISION,
    drawdown DOUBLE PRECISION,
    PRIMARY KEY (stock_key, date_key)
);

CREATE INDEX IF NOT EXISTS idx_fact_daily_metrics_date_key
    ON marts.fact_daily_metrics (date_key);
