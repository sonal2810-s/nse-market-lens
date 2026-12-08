-- 05_analytics_marts.sql: Analytics marts tables for performance, beta, correlation, sector rollup, and backtests

CREATE TABLE IF NOT EXISTS marts.stock_performance_summary (
    stock_key INTEGER PRIMARY KEY REFERENCES marts.dim_stock(stock_key),
    ticker VARCHAR(32) NOT NULL UNIQUE,
    company_name VARCHAR(255) NOT NULL,
    sector VARCHAR(128) NOT NULL,
    is_benchmark BOOLEAN NOT NULL DEFAULT FALSE,
    latest_date DATE NOT NULL,
    latest_close DOUBLE PRECISION NOT NULL,
    daily_change_pct DOUBLE PRECISION,
    return_1m DOUBLE PRECISION,
    return_6m DOUBLE PRECISION,
    return_1y DOUBLE PRECISION,
    return_5y DOUBLE PRECISION,
    annualized_return DOUBLE PRECISION NOT NULL,
    annualized_volatility DOUBLE PRECISION NOT NULL,
    sharpe_ratio DOUBLE PRECISION,
    max_drawdown DOUBLE PRECISION NOT NULL,
    beta_vs_nifty DOUBLE PRECISION,
    high_52w DOUBLE PRECISION,
    low_52w DOUBLE PRECISION,
    avg_volume_30d DOUBLE PRECISION,
    risk_free_rate DOUBLE PRECISION NOT NULL,
    computed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS marts.stock_correlation_matrix (
    ticker_a VARCHAR(32) NOT NULL,
    ticker_b VARCHAR(32) NOT NULL,
    correlation DOUBLE PRECISION NOT NULL,
    observations INTEGER NOT NULL,
    computed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (ticker_a, ticker_b)
);

CREATE TABLE IF NOT EXISTS marts.sector_performance (
    sector VARCHAR(128) PRIMARY KEY,
    stock_count INTEGER NOT NULL,
    avg_daily_change_pct DOUBLE PRECISION,
    avg_return_1m DOUBLE PRECISION,
    avg_return_6m DOUBLE PRECISION,
    avg_return_1y DOUBLE PRECISION,
    avg_return_5y DOUBLE PRECISION,
    avg_annualized_return DOUBLE PRECISION,
    avg_annualized_volatility DOUBLE PRECISION,
    avg_sharpe_ratio DOUBLE PRECISION,
    avg_max_drawdown DOUBLE PRECISION,
    computed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS marts.golden_cross_signals (
    id BIGSERIAL PRIMARY KEY,
    stock_key INTEGER NOT NULL REFERENCES marts.dim_stock(stock_key),
    ticker VARCHAR(32) NOT NULL,
    signal_date DATE NOT NULL,
    signal_type VARCHAR(16) NOT NULL,
    close_price DOUBLE PRECISION NOT NULL,
    sma_50 DOUBLE PRECISION NOT NULL,
    sma_200 DOUBLE PRECISION NOT NULL,
    CONSTRAINT uq_golden_cross_signal UNIQUE (ticker, signal_date, signal_type)
);

CREATE TABLE IF NOT EXISTS marts.golden_cross_backtest_summary (
    ticker VARCHAR(32) PRIMARY KEY,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    total_trades INTEGER NOT NULL,
    strategy_total_return DOUBLE PRECISION NOT NULL,
    buy_hold_total_return DOUBLE PRECISION NOT NULL,
    strategy_cagr DOUBLE PRECISION NOT NULL,
    buy_hold_cagr DOUBLE PRECISION NOT NULL,
    strategy_max_drawdown DOUBLE PRECISION NOT NULL,
    buy_hold_max_drawdown DOUBLE PRECISION NOT NULL,
    strategy_sharpe DOUBLE PRECISION,
    buy_hold_sharpe DOUBLE PRECISION,
    pct_time_in_market DOUBLE PRECISION NOT NULL,
    computed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS marts.golden_cross_equity_curve (
    ticker VARCHAR(32) NOT NULL,
    trade_date DATE NOT NULL,
    close DOUBLE PRECISION NOT NULL,
    sma_50 DOUBLE PRECISION,
    sma_200 DOUBLE PRECISION,
    position SMALLINT NOT NULL,
    signal_event VARCHAR(16),
    strategy_equity DOUBLE PRECISION NOT NULL,
    buy_hold_equity DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (ticker, trade_date)
);
