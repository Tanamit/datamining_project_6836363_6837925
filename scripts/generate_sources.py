#!/usr/bin/env python3
"""
Generate the extra linked data sources for the ITCS544 PaySim project.

Inputs : data/PS_20174392719_1491204439457_log.csv  (only the `step` column is read)
Outputs: data/generated/
    channel_log_2025_12_a.csv   txn_id, channel, branch_id          (first export)
    channel_log_2025_12_b.csv   txn_id, txn_channel, branch_code    (second export, renamed columns)
    branch_master.json          change log of branches (one record per branch version)
    holiday_calendar.csv        Thai public holidays, weekends, paydays per date
    dq_ground_truth.json        exactly what was injected, used to score the ETL
    branch_changes_truth.csv    which branches changed region, when, and from/to what

Design rules
  * txn_id = row number in the PaySim CSV (1-based, header excluded). It is the join key.
  * channel and branch are generated independently of isFraud (the label is never read),
    so a model cannot "discover" a pattern that we planted.
  * Everything is driven by one seed, so the output is identical on every run.
  * ASSUMPTION: PaySim has no dates. step 1 is mapped to START (2025-12-01 00:00),
    timestamp = START + (step - 1) hours.

Usage
    pip install pandas numpy holidays
    python scripts/generate_sources.py
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
START = pd.Timestamp("2025-12-01")
N_BRANCHES = 500
N_BRANCHES_CHANGED = 100
REGIONS = ["Bangkok", "Central", "North", "Northeast", "East", "South"]
TIERS = ["A", "B", "C"]
TIER_P = [0.2, 0.5, 0.3]
CHANNELS = ["APP", "ATM", "AGENT", "WEB"]
CHANNEL_P = [0.5, 0.2, 0.2, 0.1]

# Rates of injected problems (fractions of the unique transactions / master rows)
RATE_NULL_CHANNEL = 0.03
RATE_LOWER_CHANNEL = 0.05
RATE_ORPHAN_BRANCH = 0.01     # branch_id that does not exist in branch_master
RATE_DUPLICATE = 0.02         # exact duplicate rows added on top
RATE_LOWER_REGION = 0.02      # region spelled in lowercase in branch_master


def build_branch_master(rng, n_days):
    ids = np.arange(1, N_BRANCHES + 1)
    base = pd.DataFrame({
        "branch_id": ids,
        "branch_name": [f"Branch {i:03d}" for i in ids],
        "region": rng.choice(REGIONS, N_BRANCHES),
        "tier": rng.choice(TIERS, N_BRANCHES, p=TIER_P),
        "effective_date": START.strftime("%Y-%m-%d"),
    })

    changed_ids = np.sort(rng.choice(ids, N_BRANCHES_CHANGED, replace=False))
    old_region = base.set_index("branch_id").loc[changed_ids, "region"].to_numpy()
    new_region = np.array([rng.choice([r for r in REGIONS if r != old]) for old in old_region])
    day_offset = rng.integers(2, max(3, n_days - 3), N_BRANCHES_CHANGED)
    eff = (START + pd.to_timedelta(day_offset, unit="D")).strftime("%Y-%m-%d")

    changed = base.set_index("branch_id").loc[changed_ids].reset_index()
    changed["region"] = new_region
    changed["effective_date"] = eff

    truth = pd.DataFrame({
        "branch_id": changed_ids,
        "old_region": old_region,
        "new_region": new_region,
        "effective_date": eff,
    })

    master = pd.concat([base, changed], ignore_index=True)
    n_lower = int(len(master) * RATE_LOWER_REGION)
    lower_idx = rng.choice(len(master), n_lower, replace=False)
    master.loc[lower_idx, "region"] = master.loc[lower_idx, "region"].str.lower()
    return master, truth, n_lower


def build_channel_log(rng, n):
    txn_id = np.arange(1, n + 1)
    channel = pd.Series(rng.choice(CHANNELS, n, p=CHANNEL_P), dtype=object)
    branch = rng.integers(1, N_BRANCHES + 1, n)

    null_idx = rng.choice(n, int(n * RATE_NULL_CHANNEL), replace=False)
    channel.iloc[null_idx] = None

    not_null = np.setdiff1d(np.arange(n), null_idx)
    lower_idx = rng.choice(not_null, int(n * RATE_LOWER_CHANNEL), replace=False)
    channel.iloc[lower_idx] = channel.iloc[lower_idx].str.lower().to_numpy()

    orphan_idx = rng.choice(n, int(n * RATE_ORPHAN_BRANCH), replace=False)
    branch[orphan_idx] = rng.integers(900, 1000, len(orphan_idx))

    log = pd.DataFrame({"txn_id": txn_id, "channel": channel, "branch_id": branch})
    injected = {
        "null_channel": int(len(null_idx)),
        "lowercase_channel": int(len(lower_idx)),
        "orphan_branch_id": int(len(orphan_idx)),
    }
    return log, injected


def split_with_duplicates(rng, log):
    n = len(log)
    log = log.copy()
    log["_file"] = np.where(log["txn_id"] <= n // 2, "a", "b")

    dup_idx = rng.choice(n, int(n * RATE_DUPLICATE), replace=False)
    dups = log.iloc[dup_idx].copy()
    dups["_file"] = rng.choice(["a", "b"], len(dups))   # a resend may land in either export

    rows = pd.concat([log, dups], ignore_index=True)
    rows = rows.sort_values("txn_id", kind="stable").reset_index(drop=True)
    return rows, int(len(dups))


def build_calendar(n_days):
    try:
        import holidays
    except ImportError:
        raise SystemExit("Missing package 'holidays'. Run: pip install holidays")
    days = pd.date_range(START, periods=n_days, freq="D")
    th = holidays.Thailand(years=sorted({d.year for d in days}))
    cal = pd.DataFrame({"date": days.strftime("%Y-%m-%d")})
    cal["holiday_name"] = [th.get(d.date()) for d in days]
    cal["is_holiday"] = cal["holiday_name"].notna()
    cal["is_weekend"] = days.dayofweek >= 5
    cal["is_payday"] = (days.day == 25) | days.is_month_end    # our own rule, not real data
    return cal


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="data/PS_20174392719_1491204439457_log.csv")
    ap.add_argument("--out", default="data/generated")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    steps = pd.read_csv(args.csv, usecols=["step"])["step"].to_numpy()
    n = len(steps)
    max_step = int(steps.max())
    n_days = math.ceil(max_step / 24)
    print(f"PaySim rows: {n:,}  max step: {max_step}  days: {n_days}")

    rng = np.random.default_rng(SEED)

    master, branch_truth, n_lower_region = build_branch_master(rng, n_days)
    log, injected = build_channel_log(rng, n)
    rows, n_dups = split_with_duplicates(rng, log)
    cal = build_calendar(n_days)

    a = rows[rows["_file"] == "a"].drop(columns="_file")
    b = (rows[rows["_file"] == "b"].drop(columns="_file")
         .rename(columns={"channel": "txn_channel", "branch_id": "branch_code"}))

    a.to_csv(out / "channel_log_2025_12_a.csv", index=False)
    b.to_csv(out / "channel_log_2025_12_b.csv", index=False)
    master.to_json(out / "branch_master.json", orient="records", indent=2)
    cal.to_csv(out / "holiday_calendar.csv", index=False)
    branch_truth.to_csv(out / "branch_changes_truth.csv", index=False)

    ch = rows["channel"]
    ch_valid = ch.dropna()
    observed = {
        "rows_in_files": int(len(rows)),
        "exact_duplicate_rows": int(len(rows) - rows[["txn_id", "channel", "branch_id"]].drop_duplicates().shape[0]),
        "null_channel_rows": int(ch.isna().sum()),
        "lowercase_channel_rows": int((ch_valid != ch_valid.str.upper()).sum()),
        "orphan_branch_rows": int((~rows["branch_id"].between(1, N_BRANCHES)).sum()),
    }
    truth = {
        "seed": SEED,
        "assumption": "step 1 = 2025-12-01 00:00; timestamp = start + (step - 1) hours",
        "paysim_rows": n,
        "max_step": max_step,
        "days": n_days,
        "unique_transactions_in_channel_log": n,
        "injected_unique": {**injected, "duplicate_rows_added": n_dups},
        "observed_in_raw_files": observed,
        "files": {
            "channel_log_2025_12_a.csv": int(len(a)),
            "channel_log_2025_12_b.csv": int(len(b)),
        },
        "branch_master": {
            "rows": int(len(master)),
            "branches": N_BRANCHES,
            "branches_with_region_change": N_BRANCHES_CHANGED,
            "lowercase_region_rows": n_lower_region,
        },
        "holiday_calendar": {
            "days": int(len(cal)),
            "holidays": int(cal["is_holiday"].sum()),
            "paydays": int(cal["is_payday"].sum()),
        },
    }
    (out / "dq_ground_truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")

    print(json.dumps(truth, indent=2))
    print(f"Files written to {out.resolve()}")


if __name__ == "__main__":
    main()
