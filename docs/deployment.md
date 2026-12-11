# Deployment Guide — Neon Postgres, GitHub Actions & Streamlit Community Cloud

## 1. Hosted Database (Neon Postgres)

NSE Market Lens uses **two** Neon connection strings following Neon best practices:

| Variable | Endpoint Type | Used By |
|---|---|---|
| `DATABASE_URL` | **Pooled** (`-pooler`) | Streamlit frontend (`app/data_access.py`) |
| `DATABASE_URL_UNPOOLED` | **Direct** (non-pooled) | `scripts/apply_sql.py`, `ingestion/ingest.py`, `analytics/build_models.py`, `analytics/run_analytics.py` |

Both URLs use `sslmode=require`. If neither is set, the codebase falls back to local PostgreSQL (`POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`).

### Initialize Schema & Migrate Data
```powershell
# Apply sql/01_raw.sql .. sql/05_analytics_marts.sql to Neon (direct URL)
python scripts/apply_sql.py

# Option A: Copy local Postgres raw tables into Neon and rebuild marts
python scripts/migrate_to_neon.py --mode migrate

# Option B: Fetch 6 years fresh from yfinance directly into Neon
python scripts/migrate_to_neon.py --mode reload
```

---

## 2. Daily Automation (GitHub Actions)

The workflow at `.github/workflows/pipeline.yml` runs every weekday at **10:30 UTC (16:00 IST)** and can also be triggered manually (`workflow_dispatch`).

### Required GitHub Repository Secrets
In **GitHub → Settings → Secrets and variables → Actions**, add:
- `DATABASE_URL_UNPOOLED` — your Neon direct connection string (with `?sslmode=require`)
- `DATABASE_URL` — your Neon pooled connection string (with `?sslmode=require`)

### Behavior
- **Market holidays / weekends**: `ingestion/ingest.py` detects no new trading days and exits cleanly with code `0`.
- **Data quality failure**: If `raw.dq_log` records any `FAIL` check (e.g., null closes, negative volume, duplicate keys), `ingestion/ingest.py` exits with code `1` and fails the GitHub Actions job.

---

## 3. Frontend Hosting (Streamlit Community Cloud)

`ingestion/config.py` reads configuration from `st.secrets` first, falling back to `.env` / environment variables for local development.

1. Push this repository to GitHub (`.env` and `.streamlit/secrets.toml` are gitignored).
2. Go to [share.streamlit.io](https://share.streamlit.io) → **New app**.
3. Select your repository, branch (`master`), and set **Main file path** to:
   ```text
   app/main.py
   ```
4. Open **Advanced settings → Secrets** and paste:
   ```toml
   DATABASE_URL = "postgresql://USER:PASSWORD@ep-xxxx-pooler.region.aws.neon.tech/neondb?sslmode=require"
   RISK_FREE_RATE = "0.07"
   ```
5. Click **Deploy**. Streamlit Cloud installs `requirements.txt` and connects over SSL to your pooled Neon endpoint.
