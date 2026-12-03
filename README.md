# Fraud Detection Data Warehouse and Mining on PaySim (ITCS544)

Ekkasith Singmaneechai, Tanamit Ruenjit. Faculty of ICT, Mahidol University, Term 1/2026.

An ELT data warehouse (PostgreSQL 16, star schema with a Type 2 branch dimension, built with dbt: 7 models and 38 tests)
and a fraud-mining engine (XGBoost, logistic regression, Isolation Forest) on PaySim: 6,362,620 transactions,
8,213 frauds (0.129%).
Final report: `report/final/report_final.pdf`.

## Prerequisites
- Docker Desktop (Docker Compose v2), about 10 GB free disk
- Python 3.10 or newer (`python` or `py` on PATH)
- Windows PowerShell 5.1 or PowerShell 7
- The PaySim CSV from https://www.kaggle.com/datasets/ealaxi/paysim1 saved as
  `data/PS_20174392719_1491204439457_log.csv` (about 470 MB). To download it with a script instead:
  ```
  python -m pip install kagglehub
  python scripts/get_paysim.py
  ```
  `kagglehub` may ask for Kaggle API credentials. `setup.ps1` checks for the CSV before it installs any package,
  so you have to download it first.

## Run everything (one command)
```
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```
| Step | What runs | Output |
|---|---|---|
| 1 | `pip install -r requirements.txt` | `results/package_versions.txt` |
| 2 | `docker compose up -d` | PostgreSQL 16 in container `dw_postgres` |
| 3 | `sql/01_paysim_raw.sql` | `paysim_raw`, 6,362,620 rows |
| 4 | `scripts/generate_sources.py` | channel log (2 exports), branch master, holiday calendar, ground truth (seed 42) |
| 5 | `sql/07_staging_sources.sql`, `scripts/run_dbt.py build`, `sql/12_demo_counts.sql`, `sql/09_dq_scorecard.sql` | star schema, 38 dbt tests, data-quality scorecard |
| 6 | `scripts/benchmark.py`, `sql/10_indexes.sql`, `sql/14_olap_operations.sql` | `results/benchmark.csv`, `results/olap_operations.txt` (needs about 2 GB extra for a partitioned copy) |
| 7 | `scripts/mining_01_prepare.py`, `scripts/mining_02_models.py` | split 70/15/15, baselines and models |
| 8 | `scripts/mining_03` to `mining_06` | ablation, overfitting check, label shuffle, Isolation Forest |
| 9 | `scripts/mining_07_evaluation.py` | CV tuning, loss curve, ROC-AUC, confusion matrix, scalability, SHAP (10 to 25 min) |

The full log is written to `results/setup_log.txt`. SHAP values come from XGBoost's built-in TreeSHAP
(`pred_contribs=True`), so you do not need the `shap` package.

Options:
- `-From N` restarts at step N, for example after a failure.
- `-Fast` is a quick check: step 7 trains on 20% of the training rows, and step 9 runs CV on 5% with 2 folds.
  The numbers will differ slightly from a full run.
- `-SqlEtl` builds the warehouse with `sql/08_etl.sql` instead of dbt. You get the same tables, but no dbt tests run.
  `setup.ps1` also switches to this path automatically when dbt is not installed.

Expected after step 5: `fact_transaction` 6,362,620 rows, `dim_time` 743, `dim_type` 5, `dim_channel` 5,
`dim_branch` 601 (500 branches, 100 SCD2 versions, 1 UNKNOWN member), 8,213 fraud rows, 9 of 9 quality checks PASS.
With dbt you should also see `PASS=45 ERROR=0` (7 models + 38 tests).

Then run the live demo: `powershell -ExecutionPolicy Bypass -File .\demo.ps1` (see `DEMO_GUIDE_TH.md`).

Linux or macOS: `setup.ps1` does not run there, so run the same steps by hand, in the order of the table above:
`docker compose up -d`, then `docker exec -i dw_postgres psql -U dw -d dw -v ON_ERROR_STOP=1 -f /sql/<file>`
for the SQL files and `python3 scripts/<script>.py` for the Python steps. The container mounts `./data` and `./sql`
as `/data` and `/sql`.

## Layout
| Path | Content |
|---|---|
| `setup.ps1` | the one-command build described above |
| `demo.ps1`, `DEMO_GUIDE_TH.md` | live demo and its guide (Thai) |
| `run_olap.ps1` | runs the 5 OLAP queries in `sql/05_olap_queries.sql` with timing, then writes `results/olap_run1.txt` |
| `START_HERE.md` | short Thai overview of the folder |
| `dbt/` | dbt project: 7 models (`models/staging`, `models/marts`), source and model tests, 5 custom tests (`tests/`) |
| `sql/` | load (01), staging (07), plain-SQL ETL (08), quality scorecard (09), indexes (10), partitions (11), OLAP queries (05, 14), demo (12, 13) |
| `scripts/` | PaySim download, source generator, benchmark, mining steps 01 to 07, `run_dbt.py` |
| `data/` | the PaySim CSV and the generated sources (not in the repository) |
| `results/` | output of a new run (not in the repository) |
| `results_previous/` | results of the earlier full run (used where a newer run is missing) |
| `report/final/` | final report: `report_final.tex`, `fill_results.py` (writes every number from `results/` into the report), figure scripts, `fig/`, `generated/` |
| `report/` | progress report (PDF, Word) and its sources in `report/source/` |
| `docs/` | design notes, ERDs, proposal, project brief, `process.html` |
| `tracker/` | process-tracking page (open `tracker/index.html`) |

## Rebuild the report from new results
```
python report/final/fill_results.py
cd report/final
pdflatex report_final
pdflatex report_final
```
`fill_results.py` reads `results/` first and falls back to `results_previous/`. Values found in neither folder show up
in red as `[pending: ...]`.

## Connection
`.env` is copied from `.env.example`, and `setup.ps1` does this for you. It sets user `dw`, password `dwpass` and
database `dw`. Docker publishes port 5432. dbt does not read `.env`: `dbt/profiles.yml` uses the same values as
defaults, and you can override them with the environment variables `DW_HOST`, `DW_PORT`, `POSTGRES_USER`,
`POSTGRES_PASSWORD` and `POSTGRES_DB`.
