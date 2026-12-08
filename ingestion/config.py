"""Centralized configuration and stock universe for NSE Market Lens."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class StockMeta:
    """Static metadata for a tracked NSE stock or benchmark index."""

    ticker: str
    company_name: str
    sector: str
    industry: str
    is_benchmark: bool = False


BENCHMARK_TICKER = "^NSEI"

STOCK_UNIVERSE: tuple[StockMeta, ...] = (
    StockMeta("^NSEI", "Nifty 50 Index", "Index", "Market Benchmark", is_benchmark=True),
    # Energy & Utilities
    StockMeta("RELIANCE.NS", "Reliance Industries Ltd.", "Energy", "Oil, Gas & Consumable Fuels"),
    StockMeta("ONGC.NS", "Oil & Natural Gas Corporation Ltd.", "Energy", "Oil & Gas Exploration"),
    StockMeta("NTPC.NS", "NTPC Ltd.", "Utilities", "Power Generation"),
    # Information Technology
    StockMeta("TCS.NS", "Tata Consultancy Services Ltd.", "IT", "IT Consulting & Software"),
    StockMeta("INFY.NS", "Infosys Ltd.", "IT", "IT Consulting & Software"),
    StockMeta("HCLTECH.NS", "HCL Technologies Ltd.", "IT", "IT Consulting & Software"),
    StockMeta("WIPRO.NS", "Wipro Ltd.", "IT", "IT Consulting & Software"),
    # Financials
    StockMeta("HDFCBANK.NS", "HDFC Bank Ltd.", "Financials", "Private Sector Bank"),
    StockMeta("ICICIBANK.NS", "ICICI Bank Ltd.", "Financials", "Private Sector Bank"),
    StockMeta("SBIN.NS", "State Bank of India", "Financials", "Public Sector Bank"),
    StockMeta("KOTAKBANK.NS", "Kotak Mahindra Bank Ltd.", "Financials", "Private Sector Bank"),
    StockMeta("AXISBANK.NS", "Axis Bank Ltd.", "Financials", "Private Sector Bank"),
    StockMeta("BAJFINANCE.NS", "Bajaj Finance Ltd.", "Financials", "Consumer Finance / NBFC"),
    # Consumer Staples (FMCG)
    StockMeta("HINDUNILVR.NS", "Hindustan Unilever Ltd.", "Consumer Staples", "Personal & Household Products"),
    StockMeta("ITC.NS", "ITC Ltd.", "Consumer Staples", "Diversified FMCG"),
    StockMeta("NESTLEIND.NS", "Nestle India Ltd.", "Consumer Staples", "Packaged Foods"),
    # Consumer Discretionary & Auto
    StockMeta("MARUTI.NS", "Maruti Suzuki India Ltd.", "Automobile", "Passenger Vehicles"),
    StockMeta("M&M.NS", "Mahindra & Mahindra Ltd.", "Automobile", "Automobiles & Farm Equipment"),
    StockMeta("TITAN.NS", "Titan Company Ltd.", "Consumer Discretionary", "Jewellery & Watches"),
    # Healthcare / Pharma
    StockMeta("SUNPHARMA.NS", "Sun Pharmaceutical Industries Ltd.", "Healthcare", "Pharmaceuticals"),
    StockMeta("CIPLA.NS", "Cipla Ltd.", "Healthcare", "Pharmaceuticals"),
    StockMeta("DRREDDY.NS", "Dr. Reddy's Laboratories Ltd.", "Healthcare", "Pharmaceuticals"),
    # Metals, Materials & Industrials
    StockMeta("TATASTEEL.NS", "Tata Steel Ltd.", "Metals & Mining", "Steel"),
    StockMeta("HINDALCO.NS", "Hindalco Industries Ltd.", "Metals & Mining", "Aluminium & Copper"),
    StockMeta("LT.NS", "Larsen & Toubro Ltd.", "Industrials", "Engineering & Construction"),
    StockMeta("ULTRACEMCO.NS", "UltraTech Cement Ltd.", "Materials", "Cement & Building Materials"),
    # Telecom
    StockMeta("BHARTIARTL.NS", "Bharti Airtel Ltd.", "Telecom", "Wireless Telecommunication"),
)


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str
    database_url: str
    history_years: int
    risk_free_rate: float
    ingest_max_retries: int
    ingest_retry_base_seconds: float
    log_level: str

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings from environment variables with safe local defaults."""
        host = os.getenv("POSTGRES_HOST", "localhost")
        port = int(os.getenv("POSTGRES_PORT", "5432"))
        db = os.getenv("POSTGRES_DB", "nse_market_lens")
        user = os.getenv("POSTGRES_USER", "nse_user")
        password = os.getenv("POSTGRES_PASSWORD", "")

        explicit_url = os.getenv("DATABASE_URL", "").strip()
        if explicit_url:
            db_url = explicit_url
        else:
            db_url = (
                f"postgresql+psycopg2://{quote_plus(user)}:{quote_plus(password)}"
                f"@{host}:{port}/{db}"
            )

        return cls(
            postgres_host=host,
            postgres_port=port,
            postgres_db=db,
            postgres_user=user,
            postgres_password=password,
            database_url=db_url,
            history_years=int(os.getenv("HISTORY_YEARS", "6")),
            risk_free_rate=float(os.getenv("RISK_FREE_RATE", "0.07")),
            ingest_max_retries=int(os.getenv("INGEST_MAX_RETRIES", "3")),
            ingest_retry_base_seconds=float(os.getenv("INGEST_RETRY_BASE_SECONDS", "2.0")),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        )


def get_settings() -> Settings:
    """Return current application settings."""
    return Settings.from_env()
