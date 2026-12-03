#!/usr/bin/env python3
"""
Mining step 7: the extra evaluation the Final Report asks for.

  1. Hyperparameter tuning with stratified k-fold cross-validation (XGBoost, small grid, on the TRAIN part)
  2. Loss curve: log-loss per boosting round on train and validation (shows when learning stops helping)
  3. ROC-AUC next to PR-AUC for every method, plus the ROC curve picture
  4. Confusion matrices on the TEST part (threshold chosen on VALIDATION, as in mining_02)
  5. Scalability: training time, scoring throughput and test PR-AUC when the model sees
     5%, 10%, 25%, 50%, 100% of the training rows
  6. SHAP values: how much each feature pushes one prediction up or down, averaged over a sample
     (computed with XGBoost's built-in TreeSHAP, pred_contribs=True, so no extra package)

Same rules as mining_02: the label never enters the features, models learn on TRAIN only,
thresholds and early stopping use VALIDATION, TEST is scored once at the end.

Run from the project root after mining_01_prepare.py:
    python scripts/mining_07_evaluation.py            full run (about 10-25 min on a laptop)
    python scripts/mining_07_evaluation.py --fast     quick check (CV on 5% of train, 2 folds)
Output: results/mining_07_*.csv and results/mining_07_*.png
"""
import argparse
import itertools
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, precision_recall_curve,
                             roc_auc_score, roc_curve)
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler
from xgboost import DMatrix, XGBClassifier

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mining_02_models import LABEL, MONEY, SEED, best_f1_threshold, build_features, signed_log  # noqa: E402

GRID = {"max_depth": [4, 6, 8], "learning_rate": [0.05, 0.1], "min_child_weight": [1, 5]}


def make_xgb(params, pos_weight, n_estimators=400, early=True):
    return XGBClassifier(n_estimators=n_estimators, subsample=0.8, colsample_bytree=0.8,
                         tree_method="hist", scale_pos_weight=pos_weight,
                         eval_metric=["logloss", "aucpr"], early_stopping_rounds=20 if early else None,
                         random_state=SEED, n_jobs=-1, **params)


def plt_or_none():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt
    except ImportError:
        print("(matplotlib not installed, pictures skipped)")
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/mining/dataset.pkl")
    ap.add_argument("--results", default="results")
    ap.add_argument("--cv-frac", type=float, default=0.20, help="share of TRAIN rows used for the CV grid")
    ap.add_argument("--folds", type=int, default=3)
    ap.add_argument("--fast", action="store_true")
    args = ap.parse_args()
    if args.fast:
        args.cv_frac, args.folds = 0.05, 2
    res = Path(args.results)
    res.mkdir(parents=True, exist_ok=True)
    plt = plt_or_none()
    t_all = time.time()

    df = pd.read_pickle(args.data)
    X = build_features(df)
    y = df[LABEL].to_numpy()
    split = df["split"].to_numpy()
    tr, va, te = split == "train", split == "val", split == "test"
    pos_weight = float((y[tr] == 0).sum() / max((y[tr] == 1).sum(), 1))
    rng = np.random.default_rng(SEED)
    print(f"rows: train {tr.sum():,}  val {va.sum():,}  test {te.sum():,}")

    # ---------------------------------------------------------------- 1. CV tuning
    idx_tr = np.flatnonzero(tr)
    sub = idx_tr[rng.random(len(idx_tr)) < args.cv_frac]
    Xs, ys = X.iloc[sub], y[sub]
    print(f"\n[1] {args.folds}-fold stratified CV on {len(sub):,} training rows "
          f"({int(ys.sum()):,} frauds), {np.prod([len(v) for v in GRID.values()])} settings", flush=True)
    skf = StratifiedKFold(n_splits=args.folds, shuffle=True, random_state=SEED)
    cv_rows = []
    for values in itertools.product(*GRID.values()):
        params = dict(zip(GRID.keys(), values))
        scores, rounds, t0 = [], [], time.time()
        for f_tr, f_va in skf.split(Xs, ys):
            m = make_xgb(params, pos_weight)
            m.fit(Xs.iloc[f_tr], ys[f_tr], eval_set=[(Xs.iloc[f_va], ys[f_va])], verbose=False)
            scores.append(average_precision_score(ys[f_va], m.predict_proba(Xs.iloc[f_va])[:, 1]))
            rounds.append(m.best_iteration + 1)
        cv_rows.append({**params, "cv_pr_auc_mean": round(float(np.mean(scores)), 4),
                        "cv_pr_auc_std": round(float(np.std(scores)), 4),
                        "mean_rounds": int(np.mean(rounds)), "seconds": round(time.time() - t0, 1)})
        print(f"   {params}  PR-AUC {np.mean(scores):.4f} +/- {np.std(scores):.4f}", flush=True)
    cv = pd.DataFrame(cv_rows).sort_values("cv_pr_auc_mean", ascending=False)
    cv.to_csv(res / "mining_07_cv_tuning.csv", index=False)
    best = {k: cv.iloc[0][k] for k in GRID}
    best = {"max_depth": int(best["max_depth"]), "learning_rate": float(best["learning_rate"]),
            "min_child_weight": int(best["min_child_weight"])}
    print(f"   best setting: {best}")

    # ---------------------------------------------------------------- 2. final model + loss curve
    print("\n[2] training the tuned XGBoost on all training rows (loss curve on train and validation)", flush=True)
    t0 = time.time()
    xgb = make_xgb(best, pos_weight)
    xgb.fit(X[tr], y[tr], eval_set=[(X[tr], y[tr]), (X[va], y[va])], verbose=False)
    fit_seconds = time.time() - t0
    ev = xgb.evals_result()
    loss = pd.DataFrame({"round": np.arange(1, len(ev["validation_0"]["logloss"]) + 1),
                         "train_logloss": ev["validation_0"]["logloss"],
                         "val_logloss": ev["validation_1"]["logloss"],
                         "train_aucpr": ev["validation_0"]["aucpr"],
                         "val_aucpr": ev["validation_1"]["aucpr"]})
    loss.to_csv(res / "mining_07_loss_curve.csv", index=False)
    print(f"   {fit_seconds:.0f} s, best round {xgb.best_iteration + 1}")
    if plt:
        fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
        ax[0].plot(loss["round"], loss["train_logloss"], label="train")
        ax[0].plot(loss["round"], loss["val_logloss"], label="validation")
        ax[0].set_yscale("log"); ax[0].set_xlabel("boosting round"); ax[0].set_ylabel("log-loss (log scale)")
        ax[0].set_title("Loss curve"); ax[0].legend()
        ax[1].plot(loss["round"], loss["train_aucpr"], label="train")
        ax[1].plot(loss["round"], loss["val_aucpr"], label="validation")
        ax[1].set_xlabel("boosting round"); ax[1].set_ylabel("PR-AUC"); ax[1].set_title("PR-AUC per round")
        ax[1].axvline(xgb.best_iteration + 1, color="grey", ls=":", lw=1); ax[1].legend()
        fig.tight_layout(); fig.savefig(res / "mining_07_loss_curve.png", dpi=160); plt.close(fig)

    # ---------------------------------------------------------------- 3. scores for every method
    print("\n[3] ROC-AUC and PR-AUC for every method", flush=True)
    scores = {
        "platform flag": df["is_flagged_fraud"].to_numpy().astype(float),
        "rule R1": (df["type_name"].isin(["TRANSFER", "CASH_OUT"]) & (df["emptied"] == 1)).to_numpy().astype(float),
        "rule R2": ((df["type_name"] == "TRANSFER") & (df["dest_both_zero"] == 1)).to_numpy().astype(float),
    }
    Xl = X.copy()
    Xl[MONEY] = signed_log(Xl[MONEY].to_numpy())
    Xl = StandardScaler().fit(Xl[tr]).transform(Xl).astype("float32")
    lr = LogisticRegression(max_iter=300, class_weight="balanced").fit(Xl[tr], y[tr])
    scores["logistic regression"] = lr.predict_proba(Xl)[:, 1]
    t0 = time.time()
    scores["XGBoost (tuned)"] = xgb.predict_proba(X)[:, 1]
    score_seconds = time.time() - t0

    auc_rows, cm_rows = [], []
    for name, s in scores.items():
        thr = 1.0 if name in ("platform flag", "rule R1", "rule R2") else best_f1_threshold(y[va], s[va])
        pred = (s[te] >= thr).astype(int)
        tn, fp, fn, tp = confusion_matrix(y[te], pred, labels=[0, 1]).ravel()
        auc_rows.append({"model": name, "roc_auc": round(roc_auc_score(y[te], s[te]), 4),
                         "pr_auc": round(average_precision_score(y[te], s[te]), 4),
                         "threshold": round(thr, 4)})
        cm_rows.append({"model": name, "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
                        "precision": round(tp / (tp + fp), 4) if tp + fp else 0.0,
                        "recall": round(tp / (tp + fn), 4) if tp + fn else 0.0})
    auc = pd.DataFrame(auc_rows)
    cmx = pd.DataFrame(cm_rows)
    auc.to_csv(res / "mining_07_roc_pr_auc.csv", index=False)
    cmx.to_csv(res / "mining_07_confusion.csv", index=False)
    print(auc.to_string(index=False))
    print("\n[4] confusion matrices on the TEST part")
    print(cmx.to_string(index=False))

    if plt:
        fig, ax = plt.subplots(figsize=(5.2, 4.3))
        for name in ["logistic regression", "XGBoost (tuned)"]:
            fpr, tpr, _ = roc_curve(y[te], scores[name][te])
            ax.plot(fpr, tpr, label=f"{name} (ROC-AUC {roc_auc_score(y[te], scores[name][te]):.3f})")
        for name, mk in [("platform flag", "x"), ("rule R1", "o"), ("rule R2", "s")]:
            r = cmx[cmx.model == name].iloc[0]
            ax.scatter(r.fp / (r.fp + r.tn), r.tp / (r.tp + r.fn), marker=mk, s=40, label=name)
        d = np.linspace(0, 1, 2001)
        ax.plot(d, d, color="grey", ls=":", lw=1, label="random guess")
        ax.set_xscale("symlog", linthresh=1e-3); ax.set_xlim(0, 1)
        ax.set_xlabel("false-positive rate (symlog)"); ax.set_ylabel("true-positive rate (recall)")
        ax.set_title("ROC curve, test part"); ax.legend(fontsize=7, loc="lower right")
        fig.tight_layout(); fig.savefig(res / "mining_07_roc.png", dpi=160); plt.close(fig)

        show = ["platform flag", "rule R1", "logistic regression", "XGBoost (tuned)"]
        fig, axs = plt.subplots(1, 4, figsize=(12, 3.1))
        for a, name in zip(axs, show):
            r = cmx[cmx.model == name].iloc[0]
            m = np.array([[r.tn, r.fp], [r.fn, r.tp]])
            a.imshow(np.log10(m + 1), cmap="Blues")
            for i in range(2):
                for j in range(2):
                    a.text(j, i, f"{m[i, j]:,}", ha="center", va="center", fontsize=9,
                           color="white" if np.log10(m[i, j] + 1) > 4 else "black")
            a.set_xticks([0, 1], ["pred normal", "pred fraud"], fontsize=7)
            a.set_yticks([0, 1], ["true normal", "true fraud"], fontsize=7)
            a.set_title(name, fontsize=9)
        fig.tight_layout(); fig.savefig(res / "mining_07_confusion.png", dpi=160); plt.close(fig)

    # ---------------------------------------------------------------- 5. scalability
    print("\n[5] scalability vs training-data volume", flush=True)
    n_rounds = xgb.best_iteration + 1
    sc_rows = []
    for frac in [0.05, 0.10, 0.25, 0.50, 1.00]:
        part = idx_tr if frac == 1.0 else idx_tr[rng.random(len(idx_tr)) < frac]
        m = make_xgb(best, pos_weight, n_estimators=n_rounds, early=False)
        t0 = time.time()
        m.fit(X.iloc[part], y[part], verbose=False)
        fit_s = time.time() - t0
        t0 = time.time()
        s_te = m.predict_proba(X[te])[:, 1]
        pred_s = time.time() - t0
        sc_rows.append({"train_fraction": frac, "train_rows": len(part), "fit_seconds": round(fit_s, 2),
                        "test_rows": int(te.sum()), "score_seconds": round(pred_s, 2),
                        "throughput_rows_per_s": int(te.sum() / max(pred_s, 1e-9)),
                        "test_pr_auc": round(average_precision_score(y[te], s_te), 4)})
        print(f"   {frac:>4.0%}  {len(part):>9,} rows  fit {fit_s:6.1f} s  "
              f"PR-AUC {sc_rows[-1]['test_pr_auc']:.4f}", flush=True)
    sc = pd.DataFrame(sc_rows)
    sc.to_csv(res / "mining_07_scalability.csv", index=False)
    if plt:
        fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
        ax[0].plot(sc.train_rows / 1e6, sc.fit_seconds, marker="o")
        ax[0].set_xlabel("training rows (millions)"); ax[0].set_ylabel("training time (s)")
        ax[0].set_title("Training time vs data volume")
        ax[1].plot(sc.train_rows / 1e6, sc.test_pr_auc, marker="o")
        ax[1].set_xlabel("training rows (millions)"); ax[1].set_ylabel("test PR-AUC")
        ax[1].set_title("Accuracy vs data volume")
        fig.tight_layout(); fig.savefig(res / "mining_07_scalability.png", dpi=160); plt.close(fig)

    # ---------------------------------------------------------------- 6. SHAP
    print("\n[6] SHAP values (TreeSHAP) on a test sample: all test frauds + 20,000 normal rows", flush=True)
    idx_te = np.flatnonzero(te)
    fr = idx_te[y[idx_te] == 1]
    nf = idx_te[y[idx_te] == 0]
    sample = np.concatenate([fr, rng.choice(nf, size=min(20000, len(nf)), replace=False)])
    contrib = xgb.get_booster().predict(DMatrix(X.iloc[sample]), pred_contribs=True)[:, :-1]  # last col = bias
    shap = pd.DataFrame({"feature": X.columns,
                         "mean_abs_shap": np.abs(contrib).mean(axis=0),
                         "mean_shap_on_frauds": contrib[: len(fr)].mean(axis=0),
                         "mean_shap_on_normal": contrib[len(fr):].mean(axis=0)}) \
        .sort_values("mean_abs_shap", ascending=False)
    shap.round(4).to_csv(res / "mining_07_shap.csv", index=False)
    print(shap.head(8).round(3).to_string(index=False))
    if plt:
        top = shap.head(10).iloc[::-1]
        fig, ax = plt.subplots(1, 2, figsize=(10, 3.8), gridspec_kw={"width_ratios": [1, 1.3]})
        ax[0].barh(top.feature, top.mean_abs_shap)
        ax[0].set_xlabel("mean |SHAP| (log-odds)"); ax[0].set_title("Global importance")
        cols = list(X.columns)
        for k, f in enumerate(top.feature):
            v = contrib[:, cols.index(f)]
            raw = X.iloc[sample][f].to_numpy()
            lo, hi = np.nanpercentile(raw, [5, 95])
            c = np.clip((raw - lo) / (hi - lo if hi > lo else 1), 0, 1)
            jitter = rng.normal(0, 0.08, len(v))
            ax[1].scatter(v, k + jitter, c=c, cmap="coolwarm", s=2, alpha=0.5)
        ax[1].set_yticks(range(len(top)), top.feature)
        ax[1].axvline(0, color="grey", lw=0.8)
        ax[1].set_xlabel("SHAP value (blue = low feature value, red = high)")
        ax[1].set_title("Per-row effect")
        fig.tight_layout(); fig.savefig(res / "mining_07_shap.png", dpi=160); plt.close(fig)

    summary = {"best_params": best, "best_rounds": n_rounds, "cv_folds": args.folds, "cv_rows": len(sub),
               "cv_frauds": int(ys.sum()), "cv_settings": len(cv), "fit_seconds_full": round(fit_seconds, 1),
               "score_seconds_all_rows": round(score_seconds, 1),
               "scoring_throughput_rows_per_s": int(len(X) / max(score_seconds, 1e-9))}
    pd.Series(summary).to_csv(res / "mining_07_summary.csv", header=["value"])
    print(f"\n{summary}")
    print(f"Saved results/mining_07_*.csv and *.png   (total {time.time() - t_all:.0f} s)")


if __name__ == "__main__":
    main()
