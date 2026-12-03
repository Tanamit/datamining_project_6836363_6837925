#!/usr/bin/env python3
"""
Mining step 3: how much does the fraud model depend on balance arithmetic?

Idea ("ablation"): train the same XGBoost several times, each time WITHOUT one group of clues, and
see how far the test score falls. A big fall means the model leans on that group.

  all features                 the reference (should match mining_02_models.py)
  without emptied              research question 2: does the "account emptied" flag matter?
  without balance indicators   drops orig_delta, dest_delta, emptied, dest_both_zero, balance_consistent
  without any balance column   also drops the four raw balances: only type, role, time and amount are left

Everything else is identical to mining_02_models.py (same split, same XGBoost settings, threshold
chosen on the validation part, scores reported on the test part).

Needs the same libraries as step 2. Run from the project root after mining_01_prepare.py:
    python scripts/mining_03_ablation.py
Output: results/mining_03_ablation.csv
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from xgboost import XGBClassifier

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mining_02_models import LABEL, SEED, best_f1_threshold, build_features, metrics  # noqa: E402

BAL_RAW = ["oldbalanceorg", "newbalanceorig", "oldbalancedest", "newbalancedest"]
BAL_DERIVED = ["orig_delta", "dest_delta", "emptied", "dest_both_zero", "balance_consistent"]

EXPERIMENTS = [
    ("all features", []),
    ("without emptied", ["emptied"]),
    ("without balance indicators", BAL_DERIVED),
    ("without any balance column", BAL_DERIVED + BAL_RAW),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/mining/dataset.pkl")
    ap.add_argument("--results", default="results")
    args = ap.parse_args()
    res = Path(args.results)
    res.mkdir(parents=True, exist_ok=True)

    df = pd.read_pickle(args.data)
    X_all = build_features(df)
    y = df[LABEL].to_numpy()
    split = df["split"].to_numpy()
    tr, va, te = split == "train", split == "val", split == "test"
    pos_weight = float((y[tr] == 0).sum() / max((y[tr] == 1).sum(), 1))

    rows = []
    for name, drop in EXPERIMENTS:
        t0 = time.time()
        X = X_all.drop(columns=drop)
        # same settings as mining_02_models.py
        xgb = XGBClassifier(n_estimators=300, max_depth=6, learning_rate=0.1, subsample=0.8,
                            colsample_bytree=0.8, tree_method="hist", scale_pos_weight=pos_weight,
                            eval_metric="aucpr", early_stopping_rounds=20, random_state=SEED, n_jobs=-1)
        xgb.fit(X[tr], y[tr], eval_set=[(X[va], y[va])], verbose=False)
        score = xgb.predict_proba(X)[:, 1]
        thr = best_f1_threshold(y[va], score[va])
        m = metrics(name, "test", y[te], score[te], thr)
        m["features_used"] = X.shape[1]
        m["dropped"] = ", ".join(drop) if drop else "-"
        rows.append(m)
        print(f"{name:<30} PR-AUC {m['pr_auc']:.4f}  precision {m['precision']:.4f}  "
              f"recall {m['recall']:.4f}  ({time.time() - t0:.0f} s)", flush=True)

    out = pd.DataFrame(rows)[["model", "features_used", "pr_auc", "precision", "recall", "f1",
                              "tp", "fp", "fn", "dropped"]]
    out = out.rename(columns={"model": "experiment"})
    ref = out.loc[0, "pr_auc"]
    out["pr_auc_change"] = (out["pr_auc"] - ref).round(4)
    out.to_csv(res / "mining_03_ablation.csv", index=False)

    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 20)
    print("\nTEST part, XGBoost with clue groups removed:")
    print(out.drop(columns="dropped").to_string(index=False))
    print(f"\nSaved {res / 'mining_03_ablation.csv'}")


if __name__ == "__main__":
    main()
