-- 01_raw.sql: Raw ingestion tables and data quality audit logs

CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.raw_prices (
    id BIGSERIAL PRIMARY KEY,
    ticker VARCHAR(32) NOT NULL,
    trade_date DATE NOT NULL,
    open DOUBLE PRECISION,
    high DOUBLE PRECISION,
    low DOUBLE PRECISION,
    close DOUBLE PRECISION,
    adj_close DOUBLE PRECISION,
    volume BIGINT,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_raw_prices_ticker_date UNIQUE (ticker, trade_date)
);

CREATE INDEX IF NOT EXISTS idx_raw_prices_ticker_date
    ON raw.raw_prices (ticker, trade_date DESC);

CREATE TABLE IF NOT EXISTS raw.ingestion_runs (
    run_id UUID PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    status VARCHAR(16) NOT NULL,
    tickers_attempted INTEGER NOT NULL DEFAULT 0,
    tickers_succeeded INTEGER NOT NULL DEFAULT 0,
    tickers_failed INTEGER NOT NULL DEFAULT 0,
    rows_upserted INTEGER NOT NULL DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS raw.dq_log (
    id BIGSERIAL PRIMARY KEY,
    run_id UUID NOT NULL,
    run_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ticker VARCHAR(32),
    check_name VARCHAR(64) NOT NULL,
    status VARCHAR(16) NOT NULL,
    failed_rows INTEGER NOT NULL DEFAULT 0,
    details TEXT
);

CREATE INDEX IF NOT EXISTS idx_dq_log_run_id
    ON raw.dq_log (run_id, run_timestamp DESC);
