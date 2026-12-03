#!/usr/bin/env python3
"""
Mining step 1: take the model inputs out of the warehouse and split them.

What it does
  1. Exports one row per transaction from fact_transaction (joined to dim_type and dim_time)
     to data/mining/features.csv. Skipped if the file already exists (use --force to redo).
  2. Splits the rows into train 70% / validation 15% / test 15%. The split is STRATIFIED:
     every part gets the same share of fraud (about 0.13%), so the rare class is not lost.
  3. Saves data/mining/dataset.pkl (used by the next steps) and prints a short summary.

Columns exported
  label (the answer key)      is_fraud
  features (clues)            type_name, hour_of_day, day_no, dest_role, amount, the four balances,
                              orig_delta, dest_delta, emptied, dest_both_zero, balance_consistent
  kept only for reference     txn_id, is_flagged_fraud (the platform's own rule: a comparison baseline,
                              never a clue for the models)
  NOT exported on purpose     nameorig, namedest (identifiers), channel_key and branch_key (generated
                              at random), and anything built from is_fraud. Using anything built from
                              the label would be label leakage.

Needs: pandas, numpy, scikit-learn.   Run from the project root:   python scripts/mining_01_prepare.py
"""
import argparse
import shlex
import subprocess
import sys
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

SEED = 42

EXPORT_SQL = """
COPY (
  SELECT f.txn_id,
         ty.type_name,
         t.hour_of_day,
         t.day_no,
         f.dest_role,
         f.amount,
         f.oldbalanceorg, f.newbalanceorig, f.oldbalancedest, f.newbalancedest,
         f.orig_delta, f.dest_delta,
         f.emptied::int            AS emptied,
         f.dest_both_zero::int     AS dest_both_zero,
         f.balance_consistent::int AS balance_consistent,
         f.is_flagged_fraud,
         f.is_fraud
  FROM fact_transaction f
  JOIN dim_type ty USING (type_key)
  JOIN dim_time t  USING (time_key)
  ORDER BY f.txn_id
) TO STDOUT WITH (FORMAT csv, HEADER);
"""


def export_csv(cmd, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Exporting from the warehouse to {path} (about 1 minute) ...", flush=True)
    with open(path, "wb") as out:
        p = subprocess.run(cmd + ["-q", "-v", "ON_ERROR_STOP=1", "-f", "-"],
                           input=EXPORT_SQL.encode("utf-8"), stdout=out, stderr=subprocess.PIPE)
    if p.returncode != 0:
        path.unlink(missing_ok=True)
        sys.exit("export failed:\n" + p.stderr.decode("utf-8", "replace"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cmd", default="docker exec -i dw_postgres psql -U dw -d dw")
    ap.add_argument("--dir", default="data/mining")
    ap.add_argument("--results", default="results")
    ap.add_argument("--force", action="store_true", help="export again even if features.csv exists")
    args = ap.parse_args()

    cmd = shlex.split(args.cmd, posix=(sys.platform != "win32"))
    d, res = Path(args.dir), Path(args.results)
    csv_path = d / "features.csv"
    if args.force or not csv_path.exists():
        export_csv(cmd, csv_path)
    else:
        print(f"Using existing {csv_path} (use --force to export again)")

    df = pd.read_csv(csv_path)
    n, n_fraud = len(df), int(df["is_fraud"].sum())

    # stratified 70 / 15 / 15: first cut off 30%, then halve it
    idx_train, idx_rest = train_test_split(df.index, test_size=0.30, stratify=df["is_fraud"], random_state=SEED)
    idx_val, idx_test = train_test_split(idx_rest, test_size=0.50, stratify=df.loc[idx_rest, "is_fraud"],
                                         random_state=SEED)
    df["split"] = "train"
    df.loc[idx_val, "split"] = "val"
    df.loc[idx_test, "split"] = "test"
    df.to_pickle(d / "dataset.pkl")

    lines = []
    lines.append(f"rows: {n:,}   frauds: {n_fraud:,}   fraud rate: {100 * n_fraud / n:.4f}%")
    lines.append(f"accuracy of 'always not fraud': {100 * (1 - n_fraud / n):.4f}%  (looks great, catches 0 frauds)")
    lines.append("")
    lines.append("split sizes and fraud share (should be about 70/15/15 and equal fraud rate in each):")
    g = df.groupby("split")["is_fraud"].agg(rows="size", frauds="sum")
    g["fraud_pct"] = (100 * g["frauds"] / g["rows"]).round(4)
    lines.append(g.loc[["train", "val", "test"]].to_string())
    lines.append("")
    lines.append("fraud by transaction type (all rows):")
    t = df.groupby("type_name")["is_fraud"].agg(rows="size", frauds="sum")
    t["fraud_pct"] = (100 * t["frauds"] / t["rows"]).round(4)
    lines.append(t.to_string())
    lines.append("")
    lines.append("feature columns: " + ", ".join(c for c in df.columns if c not in ("txn_id", "is_fraud", "is_flagged_fraud", "split")))
    lines.append("missing values per column: " + str(int(df.isna().sum().sum())) + " in total")
    text = "\n".join(lines)

    res.mkdir(parents=True, exist_ok=True)
    (res / "mining_01_summary.txt").write_text(text + "\n", encoding="utf-8")
    print("\n" + text)
    print(f"\nSaved {d / 'dataset.pkl'} and {res / 'mining_01_summary.txt'}")


if __name__ == "__main__":
    main()
