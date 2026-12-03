#!/usr/bin/env python3
"""
Mining step 5: label-shuffle test (is there label leakage?)

Idea: if the score is earned from the clues (features), then destroying the link between clues and labels
must destroy the score. So we shuffle the fraud labels of the TRAIN and VALIDATION parts at random, train the
same XGBoost on these meaningless labels, and score it on the TEST part with its REAL labels.

  * Nothing leaks:   the score collapses to about the fraud rate (0.0013). The model has nothing to learn from.
  * Something leaks: the score stays high. A column that carries the answer would still be there.

Same split, same settings as mining_02_models.py. Repeated with 3 shuffles by default (--shuffles 10 for more) to show the spread.

Run from the project root after mining_01_prepare.py:
    python scripts/mining_05_shuffle_check.py
Output: results/mining_05_shuffle_check.csv and results/mining_05_shuffle_curve.png (if matplotlib is installed)
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve
from xgboost import XGBClassifier

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mining_02_models import LABEL, SEED, build_features  # noqa: E402


def fit_score(X, y_train_labels, y_val_labels, tr, va, pos_weight):
    xgb = XGBClassifier(n_estimators=300, max_depth=6, learning_rate=0.1, subsample=0.8, colsample_bytree=0.8,
                        tree_method="hist", scale_pos_weight=pos_weight, eval_metric="aucpr",
                        early_stopping_rounds=20, random_state=SEED, n_jobs=-1)
    xgb.fit(X[tr], y_train_labels, eval_set=[(X[va], y_val_labels)], verbose=False)
    return xgb, xgb.predict_proba(X)[:, 1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/mining/dataset.pkl")
    ap.add_argument("--results", default="results")
    ap.add_argument("--shuffles", type=int, default=3, help="how many random label shuffles to run")
    args = ap.parse_args()
    res = Path(args.results)
    res.mkdir(parents=True, exist_ok=True)

    df = pd.read_pickle(args.data)
    X = build_features(df)
    y = df[LABEL].to_numpy()
    split = df["split"].to_numpy()
    tr, va, te = split == "train", split == "val", split == "test"
    pos_weight = float((y[tr] == 0).sum() / max((y[tr] == 1).sum(), 1))
    base_rate = y[te].mean()

    rows, curves = [], {}
    xgb, s = fit_score(X, y[tr], y[va], tr, va, pos_weight)
    rows.append({"run": "real labels", "trees_used": xgb.best_iteration + 1,
                 "pr_auc_test": round(average_precision_score(y[te], s[te]), 4)})
    pass
    print(f"real labels         trees {xgb.best_iteration + 1:>3}  test PR-AUC {rows[-1]['pr_auc_test']:.4f}", flush=True)

    for k in range(args.shuffles):
        rng = np.random.default_rng(SEED + k)
        y_tr_shuf = rng.permutation(y[tr])      # fraud labels moved to random rows
        y_va_shuf = rng.permutation(y[va])
        xgb, s = fit_score(X, y_tr_shuf, y_va_shuf, tr, va, pos_weight)
        ap_ = round(average_precision_score(y[te], s[te]), 4)      # judged on the REAL test labels
        rows.append({"run": f"shuffled labels #{k + 1}", "trees_used": xgb.best_iteration + 1, "pr_auc_test": ap_})
        if k == 0:
            p, r, _ = precision_recall_curve(y[te], s[te])
            curves["shuffled labels"] = (p, r)
        print(f"shuffled labels #{k + 1}  trees {xgb.best_iteration + 1:>3}  test PR-AUC {ap_:.4f}", flush=True)

    out = pd.DataFrame(rows)
    out["fraud_rate_test"] = round(base_rate, 4)
    shuf = out[out["run"].str.startswith("shuffled")]["pr_auc_test"]
    out.to_csv(res / "mining_05_shuffle_check.csv", index=False)
    print("\n" + out.to_string(index=False))
    print(f"\nShuffled labels: median {shuf.median():.4f}, max {shuf.max():.4f}  (real labels: {rows[0]['pr_auc_test']:.4f})")
    print(f"A model with no skill scores about the fraud rate ({base_rate:.4f}).")
    print("Shuffled-label scores near that value = no label leakage.")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        s_real = fit_score(X, y[tr], y[va], tr, va, pos_weight)[1]
        p, r, _ = precision_recall_curve(y[te], s_real[te])
        fig, ax = plt.subplots(figsize=(6, 4.5))
        ax.plot(r, p, label=f"real labels (PR-AUC {rows[0]['pr_auc_test']:.3f})")
        ps, rs = curves["shuffled labels"]
        ax.plot(rs, ps, label=f"shuffled labels (PR-AUC {rows[1]['pr_auc_test']:.4f})")
        ax.axhline(base_rate, color="gray", ls="--", lw=0.8, label=f"fraud rate {base_rate:.4f}")
        ax.set_xlabel("recall (share of frauds caught)")
        ax.set_ylabel("precision (share of alarms that are fraud)")
        ax.set_xlim(0, 1.02)
        ax.set_ylim(0, 1.02)
        ax.set_title("Label-shuffle test, test part")
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(res / "mining_05_shuffle_curve.png", dpi=160)
        print("Saved the picture results/mining_05_shuffle_curve.png")
    except ImportError:
        print("(matplotlib not installed, picture skipped)")
    print(f"Saved {res / 'mining_05_shuffle_check.csv'}")


if __name__ == "__main__":
    main()
