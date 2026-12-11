# Empirical Market Findings (NSE Market Lens)

*Computed directly from PostgreSQL marts covering **2020-12-02 to 2026-12-08** across **27 Nifty 50 stocks** ($R_f = 7.0\%$).*

## 1. Best & Worst Sectors by Sharpe Ratio
- **Best overall sector**: **Telecom** (n=1) achieved an average Sharpe ratio of **0.92** with **27.93%** average CAGR.
- **Best multi-stock sector (n >= 2)**: **Automobile** (n=2) posted **0.48** average Sharpe (**20.27%** average CAGR).
- **Worst sector**: **IT** (n=4) posted **-0.15** average Sharpe (**3.44%** average CAGR).

![Sector Average Sharpe Ratio](images/sector_sharpe.png)

## 2. Banking-Stock Correlation in Drawdowns vs Normal Regimes
- **Tracked banks (5)**: AXISBANK.NS, HDFCBANK.NS, ICICIBANK.NS, KOTAKBANK.NS, SBIN.NS
- During **Nifty 50 drawdown periods** (`drawdown <= -5%`, 616 trading days), average pairwise daily return correlation across banking stocks was **0.571**.
- During **normal periods** (`drawdown > -5%`, 870 trading days), average pairwise correlation was **0.418** (higher co-movement during market stress).

## 3. Golden Cross (SMA 50 / SMA 200) vs Buy & Hold
- Across **27** equities, the lagged Golden Cross rule outperformed Buy & Hold on total return in only **4/27** stocks, while achieving a shallower max drawdown in **17/27** stocks.
- **Average Total Return**: **29.2%** (Golden Cross, invested **65.0%** of days) vs **74.7%** (Buy & Hold).
- **Average Max Drawdown**: **-31.4%** (Golden Cross) vs **-34.6%** (Buy & Hold). In a multi-year bull market, lagging trend-following misses early recoveries and underperforms simple holding before even accounting for transaction costs.

![Golden Cross vs Buy & Hold](images/golden_cross_vs_buy_hold.png)

## 4. Beta Extremes vs Nifty 50
- **Highest Beta**: **BAJFINANCE.NS** (Financials) at **1.30** with **29.35%** annualized volatility.
- **Lowest Beta**: **CIPLA.NS** (Healthcare) at **0.41** with **22.81%** annualized volatility.
