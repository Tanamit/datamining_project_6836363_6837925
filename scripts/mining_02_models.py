#!/usr/bin/env python3
"""
Mining step 2: compare four ways of guessing fraud on the same split.

  1. platform flag     the platform's own is_flagged_fraud (baseline: what exists today)
  2. rule R1           TRANSFER or CASH_OUT, and the sender's account is emptied
  3. rule R2           TRANSFER and both destination balances are zero (from profiling)
  4. logistic regression   simple statistical model
  5. XGBoost               tree ensemble, the strongest model here

How the comparison stays fair
  * Every model sees only the 14 feature columns of mining_01_prepare.py. is_fraud, is_flagged_fraud
    and txn_id are never inputs (an assertion below checks it), so there is no label leakage.
  * Models learn on the TRAIN part. The decision threshold ("how high must the score be to raise an
    alarm") is chosen on the VALIDATION part (best F1). Scores on the TEST part are reported once,
    with that fixed threshold.
  * Main metric: PR-AUC (average precision); ROC-AUC is reported next to it. Accuracy is useless here (99.87% by never alarming).
    Also reported: precision, recall, F1 at the chosen threshold, and the counts behind them.

Needs: pandas, numpy, scikit-learn, xgboost (matplotlib optional, for the PR-curve picture).
Run from the project root after mining_01_prepare.py:
    python scripts/mining_02_models.py            full run
    python scripts/mining_02_models.py --fast     quick check on 20% of the training rows
Output: results/mining_02_results.csv, mining_02_xgb_importance.csv, mining_02_pr_curve.png
"""
import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

SEED = 42
LABEL = "is_fraud"
NUMERIC = ["hour_of_day", "day_no", "amount", "oldbalanceorg", "newbalanceorig", "oldbalancedest",
           "newbalancedest", "orig_delta", "dest_delta", "emptied", "dest_both_zero", "balance_consistent"]
MONEY = ["amount", "oldbalanceorg", "newbalanceorig", "oldbalancedest", "newbalancedest",
         "orig_delta", "dest_delta"]


def build_features(df):
    """Feature table: numbers as they are, type and destination role as 0/1 columns."""
    X = df[NUMERIC].astype("float32").copy()
    for t in sorted(df["type_name"].unique()):
        X["type_" + t] = (df["type_name"] == t).astype("float32")
    X["dest_is_merchant"] = (df["dest_role"] == "MERCHANT").astype("float32")
    assert not {"is_fraud", "is_flagged_fraud", "txn_id", "split"} & set(X.columns), "label leakage!"
    return X


def signed_log(x):
    return np.sign(x) * np.log1p(np.abs(x))


def best_f1_threshold(y, score):
    p, r, thr = precision_recall_curve(y, score)
    f1 = 2 * p[:-1] * r[:-1] / np.maximum(p[:-1] + r[:-1], 1e-12)
    return float(thr[int(np.argmax(f1))])


def metrics(name, split, y, score, threshold):
    pred = score >= threshold
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    ap = average_precision_score(y, score)
    return {"model": name, "split": split, "pr_auc": round(ap, 4), "roc_auc": round(roc_auc_score(y, score), 4), "precision": round(prec, 4),
            "recall": round(rec, 4), "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn,
            "threshold": round(threshold, 4)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/mining/dataset.pkl")
    ap.add_argument("--results", default="results")
    ap.add_argument("--fast", action="store_true", help="train on 20%% of the training rows (quick check)")
    args = ap.parse_args()
    res = Path(args.results)
    res.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    df = pd.read_pickle(args.data)
    X = build_features(df)
    y = df[LABEL].to_numpy()
    split = df["split"].to_numpy()
    tr, va, te = split == "train", split == "val", split == "test"
    if args.fast:
        rng = np.random.default_rng(SEED)
        tr = tr & (rng.random(len(df)) < 0.20)
    print(f"rows: train {tr.sum():,}  val {va.sum():,}  test {te.sum():,}   features: {X.shape[1]}")

    # rule and platform scores are already 0/1, so the "threshold" is 1 (alarm when the rule fires)
    scores = {
        "platform flag": df["is_flagged_fraud"].to_numpy().astype(float),
        "rule R1 (transfer/cash-out + emptied)":
            (df["type_name"].isin(["TRANSFER", "CASH_OUT"]) & (df["emptied"] == 1)).to_numpy().astype(float),
        "rule R2 (transfer + dest both zero)":
            ((df["type_name"] == "TRANSFER") & (df["dest_both_zero"] == 1)).to_numpy().astype(float),
    }
    thresholds = {k: 1.0 for k in scores}

    # logistic regression: money columns are very skewed, so use a signed log, then standardise
    print("training logistic regression ...", flush=True)
    t1 = time.time()
    Xl = X.copy()
    Xl[MONEY] = signed_log(Xl[MONEY].to_numpy())
    scaler = StandardScaler().fit(Xl[tr])
    Xl = scaler.transform(Xl).astype("float32")
    lr = LogisticRegression(max_iter=300, class_weight="balanced")
    lr.fit(Xl[tr], y[tr])
    scores["logistic regression"] = lr.predict_proba(Xl)[:, 1]
    print(f"  done in {time.time() - t1:.0f} s", flush=True)

    # XGBoost: the weight on fraud rows lets the model care about the rare class
    print("training XGBoost ...", flush=True)
    t1 = time.time()
    pos_weight = float((y[tr] == 0).sum() / max((y[tr] == 1).sum(), 1))
    xgb = XGBClassifier(n_estimators=300, max_depth=6, learning_rate=0.1, subsample=0.8,
                        colsample_bytree=0.8, tree_method="hist", scale_pos_weight=pos_weight,
                        eval_metric="aucpr", early_stopping_rounds=20, random_state=SEED, n_jobs=-1)
    xgb.fit(X[tr], y[tr], eval_set=[(X[va], y[va])], verbose=False)
    scores["XGBoost"] = xgb.predict_proba(X)[:, 1]
    print(f"  done in {time.time() - t1:.0f} s (best round {xgb.best_iteration})", flush=True)

    # threshold from the validation part (best F1), then score validation and test
    rows = []
    for name, s in scores.items():
        thr = thresholds.get(name) or best_f1_threshold(y[va], s[va])
        rows.append(metrics(name, "val", y[va], s[va], thr))
        rows.append(metrics(name, "test", y[te], s[te], thr))
    out = pd.DataFrame(rows)
    out.to_csv(res / "mining_02_results.csv", index=False)

    pd.DataFrame({"feature": X.columns, "gain": xgb.feature_importances_}) \
        .sort_values("gain", ascending=False).to_csv(res / "mining_02_xgb_importance.csv", index=False)

    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    print("\nTEST part (the number for the report):")
    print(out[out["split"] == "test"].drop(columns="split").to_string(index=False))
    print("\nVALIDATION part (used to pick the thresholds):")
    print(out[out["split"] == "val"].drop(columns="split").to_string(index=False))
    print("\nXGBoost: most useful features")
    print(pd.read_csv(res / "mining_02_xgb_importance.csv").head(8).to_string(index=False))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(6, 4.5))
        for name in ["logistic regression", "XGBoost"]:
            p, r, _ = precision_recall_curve(y[te], scores[name][te])
            ax.plot(r, p, label=f"{name} (PR-AUC {average_precision_score(y[te], scores[name][te]):.3f})")
        for name, mk in [("platform flag", "x"), ("rule R1 (transfer/cash-out + emptied)", "o"),
                         ("rule R2 (transfer + dest both zero)", "s")]:
            m = out[(out["model"] == name) & (out["split"] == "test")].iloc[0]
            ax.scatter(m["recall"], m["precision"], marker=mk, s=45, label=name)
        ax.set_xlabel("recall (share of frauds caught)")
        ax.set_ylabel("precision (share of alarms that are fraud)")
        ax.set_xlim(0, 1.02)
        ax.set_ylim(0, 1.02)
        ax.set_title("Precision-recall on the test part")
        ax.legend(fontsize=7, loc="lower left")
        fig.tight_layout()
        fig.savefig(res / "mining_02_pr_curve.png", dpi=160)
        print("\nSaved the picture results/mining_02_pr_curve.png")
    except ImportError:
        print("\n(matplotlib not installed, picture skipped)")

    print(f"\nSaved results/mining_02_results.csv and mining_02_xgb_importance.csv   (total {time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
