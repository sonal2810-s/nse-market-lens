"""Centralized configuration and stock universe for NSE Market Lens."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, quote_plus, urlencode, urlparse, urlunparse

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _get_config_value(key: str, default: str = "") -> str:
    """Read a config value from Streamlit secrets (if available), then environment variables."""
    try:
        import streamlit as st  # noqa: PLC0415

        if key in st.secrets:
            val = st.secrets[key]
            return str(val).strip()
    except Exception:  # noqa: BLE001
        pass
    return os.getenv(key, default).strip()


def normalize_postgres_url(url: str, require_ssl_for_remote: bool = True) -> str:
    """Normalize a Postgres URL for SQLAlchemy+psycopg2 and enforce sslmode=require on remote hosts."""
    if not url:
        return url
    parsed = urlparse(url)
    scheme = parsed.scheme
    if scheme in {"postgres", "postgresql"}:
        scheme = "postgresql+psycopg2"

    query = parse_qs(parsed.query, keep_blank_values=True)
    host = (parsed.hostname or "").lower()
    is_local = host in {"localhost", "127.0.0.1", "::1", ""}
    if require_ssl_for_remote and not is_local and "sslmode" not in query:
        query["sslmode"] = ["require"]

    new_query = urlencode(query, doseq=True)
    return urlunparse(parsed._replace(scheme=scheme, query=new_query))


def redact_database_url(url: str) -> str:
    """Return a log-safe database URL with password masked."""
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.password is None:
        return url
    netloc = parsed.netloc.replace(f":{parsed.password}@", ":***@")
    return urlunparse(parsed._replace(netloc=netloc))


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
    """Application settings loaded from Streamlit secrets or environment variables."""

    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str
    database_url: str
    direct_database_url: str
    history_years: int
    risk_free_rate: float
    ingest_max_retries: int
    ingest_retry_base_seconds: float
    log_level: str

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings from st.secrets / .env with local Postgres fallback."""
        host = _get_config_value("POSTGRES_HOST", "localhost") or "localhost"
        port = int(_get_config_value("POSTGRES_PORT", "5432") or "5432")
        db = _get_config_value("POSTGRES_DB", "nse_market_lens") or "nse_market_lens"
        user = _get_config_value("POSTGRES_USER", "nse_user") or "nse_user"
        password = _get_config_value("POSTGRES_PASSWORD", "")

        local_url = (
            f"postgresql+psycopg2://{quote_plus(user)}:{quote_plus(password)}"
            f"@{host}:{port}/{db}"
        )

        pooled_raw = _get_config_value("DATABASE_URL", "")
        direct_raw = _get_config_value("DATABASE_URL_UNPOOLED", "")

        pooled_url = normalize_postgres_url(pooled_raw or direct_raw or local_url)
        direct_url = normalize_postgres_url(direct_raw or pooled_raw or local_url)

        return cls(
            postgres_host=host,
            postgres_port=port,
            postgres_db=db,
            postgres_user=user,
            postgres_password=password,
            database_url=pooled_url,
            direct_database_url=direct_url,
            history_years=int(_get_config_value("HISTORY_YEARS", "6") or "6"),
            # TODO: Replace static 0.07 default with live 10-year Indian G-sec yield feed when available.
            risk_free_rate=float(_get_config_value("RISK_FREE_RATE", "0.07") or "0.07"),
            ingest_max_retries=int(_get_config_value("INGEST_MAX_RETRIES", "3") or "3"),
            ingest_retry_base_seconds=float(_get_config_value("INGEST_RETRY_BASE_SECONDS", "2.0") or "2.0"),
            log_level=(_get_config_value("LOG_LEVEL", "INFO") or "INFO").upper(),
        )


def get_settings() -> Settings:
    """Return current application settings."""
    return Settings.from_env()
