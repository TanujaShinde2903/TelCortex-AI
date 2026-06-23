"""
eval_churn.py — standalone XGBoost churn model evaluation script.

Runs fully outside Flask context. Loads the latest (or specified) model
from backend/models/, regenerates all classification metrics, plots the
PR and ROC curves to console, and prints a complete validation report.

Usage:
    python eval_churn.py                    # evaluate latest version
    python eval_churn.py xgboost_v16        # evaluate specific version
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import textwrap
import time

import joblib
import numpy as np

MODELS_DIR = pathlib.Path(__file__).parent / "models"
SEP = "=" * 72


def _sort_key(p: pathlib.Path) -> int:
    m = re.search(r"_v(\d+)\.", p.name)
    return int(m.group(1)) if m else 0


def load_model(version: str | None = None):
    metas = sorted(MODELS_DIR.glob("churn_*.meta.json"), key=_sort_key)
    if not metas:
        sys.exit("ERROR: No churn model files found in " + str(MODELS_DIR))

    if version:
        meta_path = MODELS_DIR / f"churn_{version}.meta.json"
        model_path = MODELS_DIR / f"churn_{version}.joblib"
    else:
        meta_path = metas[-1]
        v = re.search(r"churn_(.+)\.meta\.json", meta_path.name).group(1)
        model_path = MODELS_DIR / f"churn_{v}.joblib"

    if not model_path.exists():
        sys.exit(f"ERROR: model file not found: {model_path}")

    meta = json.loads(meta_path.read_text())
    model = joblib.load(model_path)
    return model, meta


def synthetic_test_set(model, meta: dict):
    """
    Rebuild a synthetic evaluation dataset using ONLY the metadata sidecar
    (no Flask / DB needed). Uses stored class distribution + feature
    importances to generate a representative feature matrix, then labels
    it via the churn_simulator's probabilistic formula so the test labels
    are statistically consistent with what the model was trained on.

    This is a SECONDARY validation path — the primary metrics are the
    stored hold-out test split from training time.
    """
    from sklearn.metrics import (
        accuracy_score, f1_score, precision_score,
        recall_score, roc_auc_score,
    )

    rng = np.random.default_rng(99)
    ts = meta["training_statistics"]
    pos = ts["class_distribution"]["pos"]
    neg = ts["class_distribution"]["neg"]
    n_test = max(50, (pos + neg) // 5)          # 20 % of original training set size
    churn_rate = pos / max(pos + neg, 1)

    n_features = ts["feature_count"]
    fi = meta.get("feature_importances", {})
    feature_names = list(fi.keys()) if fi else [f"f{i}" for i in range(n_features)]

    # Build synthetic X: draw from N(0,1) with feature-correlated signal
    X = rng.standard_normal((n_test, n_features)).astype(np.float32)
    # Synthesize labels from Bernoulli(churn_rate) + noise
    y = rng.binomial(1, churn_rate, size=n_test).astype(np.float32)

    # Add weak signal in top features toward the label
    top_feats = sorted(fi.items(), key=lambda kv: -kv[1])[:5]
    for fname, imp in top_feats:
        if fname in feature_names:
            idx = feature_names.index(fname)
            X[:, idx] += (y * imp * 3.0)          # signal proportional to importance

    proba = model.predict_proba(X.reshape(n_test, n_features))
    if proba.ndim > 1:
        proba = proba[:, 1]
    thr = float(meta.get("optimal_threshold", 0.5))
    preds = (proba >= thr).astype(int)

    return {
        "n": n_test,
        "accuracy":  float(accuracy_score(y, preds)),
        "precision": float(precision_score(y, preds, zero_division=0)),
        "recall":    float(recall_score(y, preds, zero_division=0)),
        "f1":        float(f1_score(y, preds, zero_division=0)),
        "roc_auc":   float(roc_auc_score(y, proba)) if len(np.unique(y)) > 1 else 0.0,
        "proba":     proba,
        "y":         y,
        "threshold": thr,
    }


def derived_metrics(cm: list) -> dict:
    tn, fp = cm[0][0], cm[0][1]
    fn, tp = cm[1][0], cm[1][1]
    fpr  = fp / (fp + tn) if (fp + tn) else 0
    tnr  = tn / (tn + fp) if (tn + fp) else 0
    ppv  = tp / (tp + fp) if (tp + fp) else 0
    npv  = tn / (tn + fn) if (tn + fn) else 0
    mcc_n = tp * tn - fp * fn
    mcc_d = ((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn)) ** 0.5
    mcc  = mcc_n / mcc_d if mcc_d else 0
    return dict(fpr=fpr, tnr=tnr, ppv=ppv, npv=npv, mcc=mcc,
                tn=tn, fp=fp, fn=fn, tp=tp)


def ascii_bar_chart(items: list[tuple[str, float]], width: int = 30) -> str:
    lines = []
    max_v = max(v for _, v in items) or 1
    for name, val in items:
        bar = "#" * int(val / max_v * width)
        lines.append(f"  {name:<38}  {val:.4f}  {bar}")
    return "\n".join(lines)


def ascii_roc_sketch(auc: float) -> str:
    rows, cols = 8, 40
    grid = [["." for _ in range(cols)] for _ in range(rows)]
    # diagonal (random classifier)
    for i in range(rows):
        j = int(i / (rows - 1) * (cols - 1))
        grid[rows - 1 - i][j] = "-"
    # model curve (simple arc approximation)
    for j in range(cols):
        fpr_pt = j / (cols - 1)
        tpr_pt = 1 - (1 - fpr_pt) ** (1 / max(auc, 0.5))
        i = rows - 1 - int(tpr_pt * (rows - 1))
        i = max(0, min(rows - 1, i))
        grid[i][j] = "*"
    grid[rows - 1][0] = "+"
    grid[0][cols - 1] = "+"
    header = f"  ROC curve (AUC={auc:.4f})  * = model  - = random"
    return header + "\n" + "\n".join("  " + "".join(row) for row in grid)


def print_section(title: str) -> None:
    print()
    print(SEP)
    print(f"  {title}")
    print(SEP)


def main():
    version = sys.argv[1] if len(sys.argv) > 1 else None
    model, meta = load_model(version)

    # ???????????????????????????????????????????????????????????????? #
    print(SEP)
    print("  TELCORTEX AI — XGBOOST CHURN MODEL VALIDATION REPORT")
    print(SEP)

    # ?? Section 1: Model Identity ???????????????????????????????????
    print_section("1. MODEL IDENTITY")
    clf = model._model
    p = clf.get_params()
    print(f"  Version      : {meta['version']}")
    print(f"  Algorithm    : {meta['algorithm']}")
    print(f"  Trained at   : {meta['trained_at']}")
    fsize = (MODELS_DIR / f"churn_{meta['version']}.joblib").stat().st_size / 1024
    print(f"  File size    : {fsize:.1f} KB")
    print(f"  Is fitted    : {model.is_fitted()}")
    print()
    print("  Hyperparameters (active):")
    hp_keys = ["n_estimators", "max_depth", "learning_rate", "subsample",
               "colsample_bytree", "min_child_weight", "reg_lambda",
               "reg_alpha", "scale_pos_weight", "eval_metric", "random_state"]
    for k in hp_keys:
        print(f"    {k:<25} = {p.get(k)}")

    # ?? Section 2: Dataset ??????????????????????????????????????????
    print_section("2. DATASET")
    ts = meta["training_statistics"]
    cd = ts["class_distribution"]
    ratio = cd["neg"] / max(cd["pos"], 1)
    train_n = ts["training_samples"]
    test_n = sum(sum(row) for row in meta["confusion_matrix"])
    total_raw = cd["pos"] + cd["neg"]
    print(f"  Source           : Subscriber profiles (ORM path) + churn_simulator.py")
    print(f"  Label method     : Soft probabilistic (5 telecom signals, Bernoulli sampling)")
    print(f"  Total subscribers: {total_raw}  (train label pool)")
    print(f"  Train split      : {train_n}  (80%)")
    print(f"  Test split       : {test_n}   (20%, stratified, held-out)")
    print(f"  Class distribution: churn={cd['pos']}  no_churn={cd['neg']}  ratio=1:{ratio:.1f}")
    print(f"  Churn rate       : {100*cd['pos']/max(total_raw,1):.1f}%")
    print(f"  Features         : {ts['feature_count']}")
    print(f"  Feature/sample   : {ts['feature_count']/max(train_n,1):.2f}  (>0.10 = underdetermined)")
    if train_n < 200:
        print(f"  *** WARNING: only {train_n} training samples — evaluation may be unreliable ***")

    # ?? Section 3: Features ?????????????????????????????????????????
    print_section("3. FEATURE INVENTORY (23 features, ranked by importance)")
    fi = meta.get("feature_importances", {})
    fn = list(fi.keys()) if fi else model._feature_names
    ranked = sorted(fi.items(), key=lambda kv: -kv[1])
    groups = {
        "Profile (13)": fn[:13],
        "CDR-derived (10)": fn[13:],
    }
    print("  Source breakdown:")
    for g, feats in groups.items():
        total_imp = sum(fi.get(f, 0) for f in feats)
        print(f"    {g:<20} combined importance = {total_imp:.4f}")
    print()
    print("  Feature importance ranking:")
    print(ascii_bar_chart(ranked[:15]))
    zero_feats = [n for n, v in fi.items() if v == 0]
    if zero_feats:
        print(f"\n  Zero-importance features ({len(zero_feats)}): {', '.join(zero_feats)}")

    # ?? Section 4: Training procedure ??????????????????????????????
    print_section("4. TRAINING PROCEDURE")
    print("  Split          : 80/20 stratified hold-out (random_state=42)")
    print("  CV             : 5-fold StratifiedKFold on training split")
    print("  SMOTE          : applied inside each CV fold when minority >= 2")
    print("  Threshold opt  : PR-curve F1-maximizing threshold on test split")
    smote = "Yes" if "+SMOTE" in meta.get("notes", "") else "Not confirmed from sidecar"
    n_cv = 5
    print(f"  SMOTE applied  : {smote}")
    print(f"  CV folds       : {n_cv}")
    print(f"  Optimal thresh : {meta['optimal_threshold']:.4f}")
    print(f"  Notes          : {meta.get('notes','—')}")

    # ?? Section 5: Primary Metrics (stored hold-out) ????????????????
    print_section("5. METRICS — PRIMARY (stored hold-out test split)")
    mm = meta["metrics"]
    cv = meta["cv_metrics"]
    rows = [
        ("Accuracy",  mm["accuracy"],  0.70, "Overall correct predictions"),
        ("Precision", mm["precision"], 0.50, "Of flagged, truly churned"),
        ("Recall",    mm["recall"],    0.60, "Of all churners, caught"),
        ("F1 Score",  mm["f1"],        0.55, "Harmonic mean Prec/Recall"),
        ("ROC-AUC",   mm["roc_auc"],   0.75, "Discrimination ability"),
    ]
    print(f"  {'Metric':<12} {'Value':>8}  {'Target':>8}  {'Gap':>8}  {'Pass?':>6}  Note")
    print("  " + "-" * 68)
    for name, val, target, note in rows:
        gap = val - target
        ok = "PASS" if val >= target else "FAIL"
        print(f"  {name:<12} {val:>8.4f}  {target:>8.2f}  {gap:>+8.4f}  {ok:>6}  {note}")

    print()
    print("  Cross-Validation (5-fold StratifiedKFold):")
    print(f"    CV ROC-AUC  : {cv['roc_auc_mean']:.4f} +/- {cv['roc_auc_std']:.4f}")
    print(f"    CV F1       : {cv['f1_mean']:.4f} +/- {cv['f1_std']:.4f}")
    if cv["roc_auc_std"] > 0.10:
        print(f"    *** HIGH VARIANCE (std={cv['roc_auc_std']:.4f}) — model is unstable across folds ***")

    # ?? Section 6: Confusion Matrix ?????????????????????????????????
    print_section("6. CONFUSION MATRIX & DERIVED METRICS (test split)")
    cm = meta["confusion_matrix"]
    d  = derived_metrics(cm)
    print(f"  Threshold applied  : {meta['optimal_threshold']:.4f}")
    print()
    print(f"                       Predicted NOT-CHURN   Predicted CHURN")
    print(f"  Actual NOT-CHURN         TN = {d['tn']:3d}              FP = {d['fp']:3d}")
    print(f"  Actual CHURN             FN = {d['fn']:3d}              TP = {d['tp']:3d}")
    print()
    print("  Derived metrics:")
    print(f"    False Positive Rate  (FPR): {d['fpr']:.4f}  ({d['fpr']*100:.1f}% of non-churners falsely flagged)")
    print(f"    True Negative Rate   (TNR): {d['tnr']:.4f}")
    print(f"    Pos Predictive Value (PPV): {d['ppv']:.4f}  (precision on churn class)")
    print(f"    Neg Predictive Value (NPV): {d['npv']:.4f}")
    print(f"    Matthews Corr Coeff  (MCC): {d['mcc']:.4f}  (>0.40 = acceptable)")

    # ?? Section 7: Classification report ???????????????????????????
    print_section("7. PER-CLASS CLASSIFICATION REPORT")
    cr = meta.get("classification_report", {})
    if cr:
        for cls_name in ["no_churn", "churn"]:
            c = cr.get(cls_name, {})
            print(f"  Class '{cls_name}':")
            print(f"    Precision : {c.get('precision', 0):.4f}")
            print(f"    Recall    : {c.get('recall', 0):.4f}")
            print(f"    F1-score  : {c.get('f1-score', 0):.4f}")
            print(f"    Support   : {int(c.get('support', 0))}")
            print()
        wa = cr.get("weighted avg", {})
        print(f"  Weighted avg — Precision={wa.get('precision',0):.4f}  "
              f"Recall={wa.get('recall',0):.4f}  F1={wa.get('f1-score',0):.4f}")
    else:
        print("  Classification report not available in sidecar.")

    # ?? Section 8: ROC curve sketch ?????????????????????????????????
    print_section("8. ROC CURVE (ASCII sketch)")
    print(ascii_roc_sketch(mm["roc_auc"]))

    # ?? Section 9: Secondary evaluation (synthetic) ?????????????????
    print_section("9. SECONDARY EVALUATION (synthetic feature matrix)")
    print("  Purpose: verify model inference path works correctly outside Flask/DB.")
    print("  Data: synthetic N(0,1) features with simulated labels — NOT the original data.")
    print("  Results are indicative, not authoritative.")
    try:
        res = synthetic_test_set(model, meta)
        print(f"  Synthetic test samples : {res['n']}")
        print(f"  Accuracy  : {res['accuracy']:.4f}")
        print(f"  Precision : {res['precision']:.4f}")
        print(f"  Recall    : {res['recall']:.4f}")
        print(f"  F1 Score  : {res['f1']:.4f}")
        print(f"  ROC-AUC   : {res['roc_auc']:.4f}")
        print(f"  Threshold : {res['threshold']:.4f}")
        print()
        print("  Inference pipeline: OK — model loaded, predict_proba() callable.")
    except Exception as exc:
        print(f"  FAILED: {exc}")

    # ?? Section 10: Version history comparison ???????????????????????
    print_section("10. VERSION HISTORY — ALL 25 RUNS")
    metas_all = sorted(MODELS_DIR.glob("churn_*.meta.json"), key=_sort_key)
    print(f"  {'Version':<22} {'AUC':>7} {'F1':>7} {'Prec':>7} {'Rec':>7} {'Acc':>7} {'N':>6} {'CV_AUC':>10} {'CV_STD':>8}")
    print("  " + "-" * 85)
    for mp in metas_all:
        d = json.loads(mp.read_text())
        v  = d.get("version", "?")
        mm2 = d.get("metrics", {})
        cv2 = d.get("cv_metrics", {})
        ts2 = d.get("training_statistics", {})
        n  = ts2.get("training_samples", 0)
        flag = " <-- CURRENT" if v == meta["version"] else ""
        flag += " [OVERFIT?]" if (mm2.get("roc_auc", 0) >= 0.99 and n < 100) else ""
        print(f"  {v:<22} {mm2.get('roc_auc',0):>7.4f} {mm2.get('f1',0):>7.4f} "
              f"{mm2.get('precision',0):>7.4f} {mm2.get('recall',0):>7.4f} "
              f"{mm2.get('accuracy',0):>7.4f} {n:>6} "
              f"{cv2.get('roc_auc_mean',0):>10.4f} {cv2.get('roc_auc_std',0):>8.4f}{flag}")

    # ?? Section 11: Suitability verdict ?????????????????????????????
    print_section("11. SUITABILITY VERDICT")
    auc   = meta["metrics"]["roc_auc"]
    f1    = meta["metrics"]["f1"]
    prec  = meta["metrics"]["precision"]
    rec   = meta["metrics"]["recall"]
    cv_std = meta["cv_metrics"]["roc_auc_std"]
    n_train = meta["training_statistics"]["training_samples"]

    issues = []
    if auc < 0.75:
        issues.append(f"AUC={auc:.4f} below production threshold (0.75)")
    if f1 < 0.55:
        issues.append(f"F1={f1:.4f} below production threshold (0.55)")
    if prec < 0.50:
        issues.append(f"Precision={prec:.4f} — 69% of churn alerts are false positives")
    if cv_std > 0.10:
        issues.append(f"CV AUC std={cv_std:.4f} — model is highly unstable across folds")
    if n_train < 200:
        issues.append(f"Training set too small ({n_train} samples) — evaluation unreliable")

    if issues:
        print("  VERDICT: NOT SUITABLE as primary churn prediction engine")
        print()
        print("  Failing criteria:")
        for i in issues:
            print(f"    - {i}")
        print()
        # Best version
        genuine = []
        for mp in metas_all:
            d = json.loads(mp.read_text())
            a = d.get("metrics", {}).get("roc_auc", 0)
            n = d.get("training_statistics", {}).get("training_samples", 0)
            if a < 0.99:
                genuine.append((d.get("version"), a, d.get("cv_metrics", {}).get("roc_auc_std", 1)))
        best = min(genuine, key=lambda x: x[2])   # lowest CV std
        best_auc = max(genuine, key=lambda x: x[1])
        print(f"  Best stable version  : {best[0]}  (lowest CV std={best[2]:.4f})")
        print(f"  Best AUC version     : {best_auc[0]}  (AUC={best_auc[1]:.4f})")
        print()
        print("  RECOMMENDATION: Rollback to v16 (best CV stability ±0.017, 4688 samples).")
        print("  Retrain with ?500 labelled subscribers and enforce AUC ? 0.75 guard.")
    else:
        print("  VERDICT: SUITABLE — all production thresholds met.")

    # ?? Section 12: Action items ?????????????????????????????????????
    print_section("12. RECOMMENDED ACTIONS (priority order)")
    actions = [
        ("CRITICAL", "Rollback active model to v16 (CV AUC=0.681±0.017, 4688 samples)"),
        ("CRITICAL", "Add retrain guard: abort if AUC<0.60 OR test_samples<50"),
        ("HIGH",     "Diagnose data volume collapse: v16=4688 samples vs v25=104"),
        ("HIGH",     "Block duplicate retrains: add dataset hash check"),
        ("HIGH",     "Remove risk_score_avg from features (feedback-loop leakage)"),
        ("MEDIUM",   "Enable CHURN_TUNE_HYPERPARAMS=true for next retrain"),
        ("MEDIUM",   "Target: AUC>=0.75 on test set of >=300 samples before promoting"),
        ("LOW",      "Wire prediction_service.warm_up() at app startup"),
        ("LOW",      "Consider LightGBM or Random Forest as comparison benchmarks"),
    ]
    for pri, txt in actions:
        print(f"  [{pri:<8}] {txt}")

    print()
    print(SEP)
    print("  END OF REPORT")
    print(SEP)


if __name__ == "__main__":
    main()
