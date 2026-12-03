# demo.ps1 : live demo, one step at a time.
# Run from the project root (the folder that has docker-compose.yml, sql\, scripts\, results\):
#     powershell -ExecutionPolicy Bypass -File .\demo.ps1
# Options:
#     -RunEtl        really re-run 07 + 08 in step 2 (slow, several minutes). Default: show the counts only.
#     -From 3        start at step 3 (useful if something failed and you want to continue)
# psql output is also saved to results\demo_log.txt as a backup to show if something breaks.
param(
    [switch]$RunEtl,
    [int]$From = 1
)

$PSQL = "docker exec -i dw_postgres psql -U dw -d dw"
New-Item -ItemType Directory -Force results | Out-Null
"=== demo run $(Get-Date) ===" | Out-File -Append -Encoding utf8 results\demo_log.txt

function Step($n, $title) {
    Write-Host ""
    Write-Host "==================================================" -ForegroundColor Cyan
    Write-Host " STEP $n : $title" -ForegroundColor Cyan
    Write-Host "==================================================" -ForegroundColor Cyan
}
function Pause-Demo { Read-Host "Press Enter for the next step" | Out-Null }
function Run-Sql($file) { Invoke-Expression "$PSQL -f /sql/$file" 2>&1 | Tee-Object -FilePath results\demo_log.txt -Append }

# ---------- 1. start the database ----------
if ($From -le 1) {
    Step 1 "Start PostgreSQL 16 in Docker"
    docker compose up -d
    Write-Host "Waiting for the database..."
    for ($i = 0; $i -lt 30; $i++) {
        docker exec dw_postgres pg_isready -U dw -d dw 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
        Start-Sleep -Seconds 2
    }
    docker exec dw_postgres pg_isready -U dw -d dw
    Pause-Demo
}

# ---------- 2. ETL and row counts ----------
if ($From -le 2) {
    Step 2 "ELT: staging -> star schema, then row counts"
    if ($RunEtl) {
        Run-Sql "07_staging_sources.sql"
        Run-Sql "08_etl.sql"
    } else {
        Write-Host "(ETL was run before the demo; use -RunEtl to run it live)" -ForegroundColor DarkGray
    }
    Write-Host "Expect: fact_transaction 6,362,620 = paysim_raw, fraud rows 8,213" -ForegroundColor Yellow
    Run-Sql "12_demo_counts.sql"
    Pause-Demo
}

# ---------- 3. data quality + SCD Type 2 ----------
if ($From -le 3) {
    Step 3 "Data quality scorecard (expect PASS on every check)"
    Run-Sql "09_dq_scorecard.sql"
    Pause-Demo
    Step 3 "SCD Type 2: one branch that moved region has two versions"
    Run-Sql "scd2_example.sql"
    Pause-Demo
}

# ---------- 4. index speed-up on Q3 ----------
if ($From -le 4) {
    Step 4 "Q3 without and with indexes (compare the two 'Execution Time' lines)"
    Run-Sql "13_demo_q3_index.sql"
    Pause-Demo
}

# ---------- 5. saved results ----------
if ($From -le 5) {
    Step 5 "Benchmark results (median ms, 5 runs)"
    if (Test-Path results\benchmark.csv) {
        Import-Csv results\benchmark.csv | Format-Table config, query, median_ms -AutoSize
    } else { Write-Host "results\benchmark.csv not found" -ForegroundColor Red }

    Step 5 "Fraud models on the test part (1,232 frauds)"
    if (Test-Path results\mining_02_results.csv) {
        Import-Csv results\mining_02_results.csv | Where-Object { $_.split -eq "test" } |
            Format-Table model, pr_auc, precision, recall, tp, fp, fn -AutoSize
    } else { Write-Host "results\mining_02_results.csv not found" -ForegroundColor Red }

    Step 5 "Unsupervised: Isolation Forest never sees the fraud label"
    if (Test-Path results\mining_06_isolation_forest.csv) {
        Import-Csv results\mining_06_isolation_forest.csv |
            Format-Table model, pr_auc, alarms, tp, fp, fn, precision, recall -AutoSize
    } else { Write-Host "results\mining_06_isolation_forest.csv not found (run: py scripts\mining_06_isolation_forest.py)" -ForegroundColor Yellow }
}

Write-Host ""
Write-Host "Demo finished. Full log: results\demo_log.txt" -ForegroundColor Green
