param(
    [Parameter(Position = 0)]
    [ValidateSet("up", "down", "pg-start", "pg-stop", "ingest", "model", "analytics", "pipeline", "app", "test")]
    [string]$Command = "pipeline"
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

$PgBin = Join-Path $Root ".postgres\pgsql\bin"
$PgData = Join-Path $Root ".postgres\data"
$PgLog = Join-Path $Root ".postgres\postgres.log"

switch ($Command) {
    "up"        { docker compose up -d }
    "down"      { docker compose down }
    "pg-start"  {
        & (Join-Path $PgBin "pg_ctl.exe") -D $PgData -l $PgLog -o "-p 5432" start
    }
    "pg-stop"   {
        & (Join-Path $PgBin "pg_ctl.exe") -D $PgData stop
    }
    "ingest"    { & $Python -m ingestion.ingest }
    "model"     { & $Python -m analytics.build_models }
    "analytics" { & $Python -m analytics.run_analytics }
    "pipeline"  {
        & $Python -m ingestion.ingest
        & $Python -m analytics.build_models
        & $Python -m analytics.run_analytics
    }
    "app"       { & $Python -m streamlit run app/main.py }
    "test"      { & $Python -m pytest -v }
}
