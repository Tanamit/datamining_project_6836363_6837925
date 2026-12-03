#!/usr/bin/env python3
"""Run dbt on the project in ./dbt without needing the 'dbt' command on PATH.

    python scripts/run_dbt.py build      models + all tests (what setup.ps1 runs)
    python scripts/run_dbt.py test       tests only
    python scripts/run_dbt.py docs generate
Connection settings: dbt/profiles.yml (defaults match .env.example; override with DW_HOST, DW_PORT,
POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB).
"""
import sys
from pathlib import Path

from dbt.cli.main import dbtRunner

root = Path(__file__).resolve().parent.parent / "dbt"
args = sys.argv[1:] or ["build"]
res = dbtRunner().invoke(args + ["--project-dir", str(root), "--profiles-dir", str(root)])
sys.exit(0 if res.success else 1)
