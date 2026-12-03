# setup.ps1 : build EVERYTHING from zero (database, warehouse, benchmark, models).
# Run from this folder:   powershell -ExecutionPolicy Bypass -File .\setup.ps1
# Before running: Docker Desktop is open, Python 3.10+ is installed, and the PaySim CSV is in data\
#   data\PS_20174392719_1491204439457_log.csv   (download from kaggle.com/datasets/ealaxi/paysim1)
# Options:
#   -From 4      start at step 4 (to continue after a failure)
#   -Fast        train models on 20% of training rows in step 7 (quick check; numbers differ slightly)
#   -SqlEtl      build the star schema with sql\08_etl.sql instead of dbt (same tables, no dbt tests)
# A full log is saved to results\setup_log.txt.
param([int]$From = 1, [switch]$Fast, [switch]$SqlEtl)

$ErrorActionPreference = "Continue"   # native tools print notices on stderr; we check exit codes instead
$PSQL = "docker exec -i dw_postgres psql -U dw -d dw -v ON_ERROR_STOP=1"
New-Item -ItemType Directory -Force results, data | Out-Null
Start-Transcript -Path results\setup_log.txt -Append | Out-Null

function Step($n, $title) {
    Write-Host ""
    Write-Host "=== STEP $n / 9 : $title ===" -ForegroundColor Cyan
}
function Check($what) {
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED at: $what  (fix it, then run .\setup.ps1 -From <this step>)" -ForegroundColor Red
        Stop-Transcript | Out-Null; exit 1
    }
}
function Run-Sql($file) { Invoke-Expression "$PSQL -f /sql/$file"; Check $file }

# Use "python" if it works, otherwise the Windows launcher "py"
$PY = "python"
try { & python --version 2>$null | Out-Null; if ($LASTEXITCODE -ne 0) { $PY = "py" } } catch { $PY = "py" }
Write-Host "Using Python command: $PY"

# ---------- 0. checks ----------
if (-not (Test-Path data\PS_20174392719_1491204439457_log.csv)) {
    Write-Host "Missing data\PS_20174392719_1491204439457_log.csv  (download PaySim from Kaggle first)" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env from .env.example" }

# ---------- 1. Python packages ----------
if ($From -le 1) {
    Step 1 "Install Python packages"
    & $PY -m pip install -r requirements.txt; Check "pip install"
    & $PY -m pip freeze | Out-File -Encoding ascii results\package_versions.txt
}

# ---------- 2. start PostgreSQL ----------
if ($From -le 2) {
    Step 2 "Start PostgreSQL 16 in Docker"
    docker compose up -d; Check "docker compose up"
    for ($i = 0; $i -lt 60; $i++) {
        docker exec dw_postgres pg_isready -U dw -d dw 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
        Start-Sleep -Seconds 2
    }
    docker exec dw_postgres pg_isready -U dw -d dw; Check "database not ready"
}

# ---------- 3. load PaySim ----------
if ($From -le 3) {
    Step 3 "Load PaySim into paysim_raw (expect 6,362,620 rows, a few minutes)"
    Run-Sql "01_paysim_raw.sql"
}

# ---------- 4. generate the extra sources ----------
if ($From -le 4) {
    Step 4 "Generate channel log, branch master, holiday calendar (with injected errors)"
    & $PY scripts\generate_sources.py; Check "generate_sources.py"
}

# ---------- 5. staging + ELT + quality ----------
if ($From -le 5) {
    Step 5 "Staging, ELT to star schema, data quality scorecard"
    Run-Sql "07_staging_sources.sql"
    $useDbt = -not $SqlEtl
    if ($useDbt) {
        & $PY -c "import dbt.cli.main" 2>$null
        if ($LASTEXITCODE -ne 0) { Write-Host "dbt is not installed, using sql\08_etl.sql instead" -ForegroundColor Yellow; $useDbt = $false }
    }
    if ($useDbt) {
        Write-Host "ELT with dbt: 7 models + 38 tests (log in dbt\logs\dbt.log)"
        & $PY scripts\run_dbt.py build; Check "dbt build (python scripts\run_dbt.py build)"
    } else {
        Run-Sql "08_etl.sql"
    }
    Run-Sql "12_demo_counts.sql"
    Run-Sql "09_dq_scorecard.sql"
}

# ---------- 6. benchmark ----------
if ($From -le 6) {
    Step 6 "OLAP benchmark A / B / C (slow: builds a partitioned copy, about 2 GB disk)"
    & $PY scripts\benchmark.py; Check "benchmark.py"
    Run-Sql "10_indexes.sql"     # leave the database in configuration B for the demo
    Write-Host "OLAP operations (roll-up, drill-down, slice, dice, pivot) -> results\olap_operations.txt"
    Invoke-Expression "$PSQL -f /sql/14_olap_operations.sql" | Out-File -Encoding utf8 results\olap_operations.txt
    Check "14_olap_operations.sql"
}

# ---------- 7. mining ----------
if ($From -le 7) {
    Step 7 "Export data and train models"
    & $PY scripts\mining_01_prepare.py; Check "mining_01_prepare.py"
    if ($Fast) { & $PY scripts\mining_02_models.py --fast } else { & $PY scripts\mining_02_models.py }
    Check "mining_02_models.py"
}

# ---------- 8. extra checks (ablation, overfit, label shuffle) ----------
if ($From -le 8) {
    Step 8 "Ablation, overfit check, label-shuffle check, Isolation Forest (unsupervised)"
    & $PY scripts\mining_03_ablation.py;            Check "mining_03_ablation.py"
    & $PY scripts\mining_04_overfit_check.py;       Check "mining_04_overfit_check.py"
    & $PY scripts\mining_05_shuffle_check.py --shuffles 10; Check "mining_05_shuffle_check.py"
    & $PY scripts\mining_06_isolation_forest.py;     Check "mining_06_isolation_forest.py"
}

# ---------- 9. final-report evaluation ----------
if ($From -le 9) {
    Step 9 "CV tuning, loss curve, ROC-AUC, confusion matrix, scalability, SHAP (10-25 min)"
    if ($Fast) { & $PY scripts\mining_07_evaluation.py --fast } else { & $PY scripts\mining_07_evaluation.py }
    Check "mining_07_evaluation.py"
}

Write-Host ""
Write-Host "All done. Now run the demo:  .\demo.ps1" -ForegroundColor Green
Write-Host "Results are in results\ ; full log in results\setup_log.txt"
Stop-Transcript | Out-Null
