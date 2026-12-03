#!/usr/bin/env python3
"""
Mining step 6: Isolation Forest, the UNSUPERVISED model promised in the proposal.

Idea in one line: an Isolation Forest never sees the fraud label. It cuts the data at random again and
again; a row that gets separated from the rest after only a few cuts is "strange" (an anomaly).
We then open the answer key ONLY to grade it.

Two runs
  A. all transaction types
  B. TRANSFER and CASH_OUT only (the only types that contain fraud; a domain filter, not the label)

How it is graded (test part, 1,232 frauds)
  * PR-AUC of the anomaly score (same metric as the supervised models, so they can be compared)
  * alarm budget = flag the top-N most strange rows, N = number of frauds expected in that part
    (0.13% of rows, the base rate known from the training part) -> tp / fp / fn / precision / recall
  * agreement rate = share of flagged rows that really are fraud (= precision at that budget)
  * silhouette score on a 20,000-row sample: how clearly "flagged" and "not flagged" separate
    in the feature space (the proposal's anomaly-detection metric)

Output: results/mining_06_isolation_forest.csv
Needs: pandas, numpy, scikit-learn.   Run from the project root:
    py scripts/mining_06_isolation_forest.py
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, roc_auc_score, silhouette_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mining_02_models import LABEL, MONEY, SEED, build_features, signed_log  # noqa: E402


def evaluate(name, X, y, split, keep):
    tr = (split == "train") & keep
    te = (split == "test")
    t0 = time.time()
    model = IsolationForest(n_estimators=200, max_samples=256, random_state=SEED, n_jobs=-1)
    model.fit(X[tr])                              # no y here: the label is never used for training
    score = np.full(len(X), np.nan)
    score[keep] = -model.score_samples(X[keep])   # higher = more strange
    lowest = np.nanmin(score)
    score[~keep] = lowest                          # rows outside the filter are never flagged

    y_te, s_te = y[te], score[te]
    base_rate = y[split == "train"].mean()        # fraud share known from the training part
    budget = int(round(base_rate * te.sum()))     # how many alarms we can afford
    order = np.argsort(-s_te)
    flagged = np.zeros(len(s_te), dtype=bool)
    flagged[order[:budget]] = True
    tp = int((flagged & (y_te == 1)).sum())
    fp = int((flagged & (y_te == 0)).sum())
    fn = int((~flagged & (y_te == 1)).sum())

    rng = np.random.default_rng(SEED)
    idx = rng.choice(np.where(te & keep)[0], size=min(20000, int((te & keep).sum())), replace=False)
    lab = np.isin(idx, np.where(te)[0][order[:budget]]).astype(int)
    sil = float(silhouette_score(X[idx], lab)) if 0 < lab.sum() < len(lab) else float("nan")

    row = {"model": name, "split": "test",
           "pr_auc": round(average_precision_score(y_te, s_te), 4),
           "roc_auc": round(roc_auc_score(y_te, s_te), 4),
           "alarms": budget, "tp": tp, "fp": fp, "fn": fn,
           "precision": round(tp / budget, 4) if budget else 0.0,
           "recall": round(tp / (tp + fn), 4),
           "agreement_rate": round(tp / budget, 4) if budget else 0.0,
           "silhouette_sample": round(sil, 4),
           "seconds": round(time.time() - t0, 1)}
    print(row)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/mining/dataset.pkl")
    ap.add_argument("--results", default="results")
    args = ap.parse_args()
    res = Path(args.results)
    res.mkdir(parents=True, exist_ok=True)

    df = pd.read_pickle(args.data)
    Xdf = build_features(df)
    for c in MONEY:                               # money spans 0 to tens of millions; log keeps it comparable
        Xdf[c] = signed_log(Xdf[c])
    X = Xdf.to_numpy()
    y = df[LABEL].to_numpy()
    split = df["split"].to_numpy()
    print(f"test rows {int((split == 'test').sum()):,}  test frauds {int(y[split == 'test'].sum()):,}")

    rows = [
        evaluate("isolation forest (all types)", X, y, split, np.ones(len(df), dtype=bool)),
        evaluate("isolation forest (TRANSFER + CASH_OUT only)", X, y, split,
                 df["type_name"].isin(["TRANSFER", "CASH_OUT"]).to_numpy()),
    ]
    out = res / "mining_06_isolation_forest.csv"
    pd.DataFrame(rows).to_csv(out, index=False)
    print(f"\nsaved {out}")
    print("compare: random guessing PR-AUC ~0.0013, XGBoost (supervised) 0.998 -> see mining_02_results.csv")


if __name__ == "__main__":
    main()
