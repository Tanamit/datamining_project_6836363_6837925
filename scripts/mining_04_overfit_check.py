#!/usr/bin/env python3
"""
Mining step 4: is XGBoost overfitting?

Overfitting = the model scores very well on the data it learned from (train) but clearly worse on data it
has not seen. So we score the SAME model on train, validation and test and compare.

We also repeat the test with smaller models (depth 2 and 3, fewer trees). A model that memorises the training
set needs many deep trees. If a tiny model scores the same, the pattern is simple and nothing is memorised.

Run from the project root after mining_01_prepare.py:
    python scripts/mining_04_overfit_check.py
Output: results/mining_04_overfit_check.csv
"""
import argparse
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import average_precision_score
from xgboost import XGBClassifier

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mining_02_models import LABEL, SEED, build_features  # noqa: E402

SETTINGS = [
    ("depth 6, up to 300 trees (as in step 2)", dict(max_depth=6, n_estimators=300)),
    ("depth 3, up to 300 trees", dict(max_depth=3, n_estimators=300)),
    ("depth 2, up to 300 trees", dict(max_depth=2, n_estimators=300)),
    ("depth 2, only 10 trees", dict(max_depth=2, n_estimators=10)),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/mining/dataset.pkl")
    ap.add_argument("--results", default="results")
    args = ap.parse_args()
    res = Path(args.results)
    res.mkdir(parents=True, exist_ok=True)

    df = pd.read_pickle(args.data)
    X = build_features(df)
    y = df[LABEL].to_numpy()
    split = df["split"].to_numpy()
    tr, va, te = split == "train", split == "val", split == "test"
    pos_weight = float((y[tr] == 0).sum() / max((y[tr] == 1).sum(), 1))

    rows = []
    for name, kw in SETTINGS:
        xgb = XGBClassifier(learning_rate=0.1, subsample=0.8, colsample_bytree=0.8, tree_method="hist",
                            scale_pos_weight=pos_weight, eval_metric="aucpr", early_stopping_rounds=20,
                            random_state=SEED, n_jobs=-1, **kw)
        xgb.fit(X[tr], y[tr], eval_set=[(X[va], y[va])], verbose=False)
        s = xgb.predict_proba(X)[:, 1]
        r = {"model": name, "trees_used": xgb.best_iteration + 1}
        for part, m in (("train", tr), ("val", va), ("test", te)):
            r["pr_auc_" + part] = round(average_precision_score(y[m], s[m]), 4)
        r["train_minus_test"] = round(r["pr_auc_train"] - r["pr_auc_test"], 4)
        rows.append(r)
        print(f"{name:<42} trees {r['trees_used']:>3}  train {r['pr_auc_train']:.4f}  "
              f"val {r['pr_auc_val']:.4f}  test {r['pr_auc_test']:.4f}", flush=True)

    out = pd.DataFrame(rows)
    out.to_csv(res / "mining_04_overfit_check.csv", index=False)
    pd.set_option("display.width", 200)
    print("\n" + out.to_string(index=False))
    print(f"\nSaved {res / 'mining_04_overfit_check.csv'}")
    print("Reading: overfitting shows as 'train' clearly above 'test'. Equal scores = no overfitting.")


if __name__ == "__main__":
    main()
