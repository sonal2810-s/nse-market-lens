# Power BI Desktop Setup Guide — NSE Market Lens

## 1. Apply the BI Views
Run `scripts/apply_sql.py --up-to 6` (or execute `sql/06_powerbi_views.sql`) against your Neon or local PostgreSQL database to create the `bi` schema views:
- `bi.vw_dim_stock`
- `bi.vw_dim_date`
- `bi.vw_fact_daily_equity`
- `bi.vw_stock_summary`
- `bi.vw_sector_summary`
- `bi.vw_golden_cross_backtest`
- `bi.vw_dq_latest`

## 2. Connect Power BI Desktop to PostgreSQL
1. Open **Power BI Desktop** → **Get Data** → **Database** → **PostgreSQL database**.
2. Enter:
   - **Server**: your Neon hostname (e.g. `ep-xxxx.us-east-2.aws.neon.tech`) or `localhost:5432`
   - **Database**: `neondb` (Neon) or `nse_market_lens` (local)
   - **Data Connectivity mode**: **Import** (recommended for fast DAX slicers)
3. Under **Database** credentials, enter your Postgres username & password (Neon requires SSL, which Power BI enables by default).
4. Select all 7 `bi.vw_*` views and click **Load**.

## 3. Configure Star Schema Relationships
In **Model view**:
- `bi.vw_dim_stock[stock_key]` (1) → `bi.vw_fact_daily_equity[stock_key]` (*)
- `bi.vw_dim_date[date_key]` (1) → `bi.vw_fact_daily_equity[date_key]` (*)
- `bi.vw_dim_stock[stock_key]` (1) → `bi.vw_stock_summary[stock_key]` (1)

## 4. Apply Theme & Measures
1. Go to **View** → **Themes** → **Browse for themes** → select `dashboard/theme.json`.
2. Create a `_Measures` table or add the DAX measures from `dashboard/measures.dax`.
3. Recommended report pages: **Market Overview**, **Sector & Risk Matrix**, **Golden Cross Backtest**, and **Data Quality**.
