"""
XGBoostChurnModel — primary churn prediction algorithm.

Hyperparameters are tuned for telecom churn characteristics:
  - Class imbalance handled via scale_pos_weight
  - AUC as eval metric (better for imbalanced targets than accuracy)
  - Shallow trees (max_depth=5) to prevent overfitting on small datasets
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np

from app.ml.base_model import BaseChurnModel, TrainMetrics

logger = logging.getLogger(__name__)


class XGBoostChurnModel(BaseChurnModel):
    algorithm = "xgboost"

    def __init__(self):
        self._model = None
        self._feature_names: list[str] = []

    def _build_model(self, scale_pos_weight: float = 1.0):
        try:
            from xgboost import XGBClassifier
        except ImportError as exc:
            raise ImportError(
                "xgboost is required. Install it with: pip install xgboost>=2.0.0"
            ) from exc

        return XGBClassifier(
            n_estimators=200,
            max_depth=5,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            scale_pos_weight=scale_pos_weight,
            eval_metric="auc",
            use_label_encoder=False,
            random_state=42,
            n_jobs=-1,
            verbosity=0,
        )

    def train(self, X: np.ndarray, y: np.ndarray, feature_names: list[str] | None = None) -> TrainMetrics:  # noqa: C901
        import os
        import time
        from sklearn.model_selection import train_test_split, StratifiedKFold, RandomizedSearchCV
        from sklearn.metrics import (
            accuracy_score,
            f1_score,
            precision_score,
            recall_score,
            roc_auc_score,
            precision_recall_curve,
        )

        try:
            from xgboost import XGBClassifier
        except ImportError as exc:
            raise ImportError(
                "xgboost is required. Install it with: pip install xgboost>=2.0.0"
            ) from exc

        t_total = time.time()
        self._feature_names = feature_names or [f"f{i}" for i in range(X.shape[1])]

        pos = int(y.sum())
        neg = len(y) - pos
        scale_pos_weight = neg / pos if pos > 0 else 1.0
        n_cv_folds = int(os.getenv("CHURN_CV_FOLDS", "5"))
        tune_hyperparams = os.getenv("CHURN_TUNE_HYPERPARAMS", "false").lower() == "true"
        n_samples = len(X)

        logger.info(
            "[XGBoost] train() called — X.shape=%s y.shape=%s pos=%d neg=%d "
            "churn_rate=%.2f%% scale_pos_weight=%.2f tune=%s cv_folds=%d",
            X.shape, y.shape, pos, neg,
            100 * pos / len(y) if len(y) else 0,
            scale_pos_weight, tune_hyperparams, n_cv_folds,
        )

        # ── Label distribution diagnostic ─────────────────────────────── #
        logger.info(
            "[XGBoost] label distribution — total=%d  churn(1)=%d (%.1f%%)  "
            "no_churn(0)=%d (%.1f%%)",
            n_samples, pos, 100 * pos / n_samples if n_samples else 0,
            neg, 100 * neg / n_samples if n_samples else 0,
        )
        if n_samples < 200:
            logger.warning(
                "[XGBoost] SMALL DATASET WARNING — only %d training samples. "
                "With %d features the feature/sample ratio is %.2f; metrics may be "
                "unreliable. Collect ≥ 500 subscribers for production-grade evaluation.",
                n_samples, X.shape[1], X.shape[1] / n_samples,
            )

        # ── Pre-training leakage detector ─────────────────────────────── #
        try:
            from scipy.stats import pointbiserialr as _pbr
            leaky_features: list[str] = []
            corr_lines: list[str] = []
            for i, fname in enumerate(self._feature_names):
                r, _ = _pbr(y, X[:, i])
                marker = "  *** HIGH ***" if abs(r) > 0.6 else ""
                corr_lines.append(f"  {fname:<35s}  r={r:+.4f}{marker}")
                if abs(r) > 0.6:
                    leaky_features.append(fname)
            logger.info(
                "[XGBoost] feature-label point-biserial correlations:\n%s",
                "\n".join(corr_lines),
            )
            if leaky_features:
                logger.warning(
                    "[XGBoost] LEAKAGE WARNING — %d feature(s) have |r| > 0.6 with "
                    "the churn label: %s. This suggests the label generator uses "
                    "feature values directly, which inflates evaluation metrics.",
                    len(leaky_features), leaky_features,
                )
        except ImportError:
            logger.info("[XGBoost] scipy not available — skipping leakage check")

        # ── 80/20 stratified hold-out split ─────────────────────────────── #
        stratify = y if pos >= 2 else None
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=stratify,
        )
        logger.info(
            "[XGBoost] train/test split — train=%d test=%d stratified=%s",
            len(X_train), len(X_test), stratify is not None,
        )

        # ── SMOTE (optional — requires imbalanced-learn) ─────────────────── #
        X_train_fit, y_train_fit = X_train.copy(), y_train.copy()
        smote_applied = False
        try:
            from imblearn.over_sampling import SMOTE
            n_min = int(y_train.sum())
            if n_min >= 2:
                k_neighbors = min(5, n_min - 1)
                X_train_fit, y_train_fit = SMOTE(
                    random_state=42, k_neighbors=k_neighbors
                ).fit_resample(X_train, y_train)
                smote_applied = True
                logger.info(
                    "[XGBoost] SMOTE applied — before: pos=%d neg=%d | after: pos=%d neg=%d",
                    int(y_train.sum()), len(y_train) - int(y_train.sum()),
                    int(y_train_fit.sum()), len(y_train_fit) - int(y_train_fit.sum()),
                )
            else:
                logger.info(
                    "[XGBoost] SMOTE skipped — minority class too small (%d samples)", n_min
                )
        except ImportError:
            logger.info("[XGBoost] imbalanced-learn not installed — using scale_pos_weight only")

        # ── Base hyperparameters (may be overridden by tuning) ────────────── #
        # For small datasets (< 500 rows) apply tighter regularisation to
        # reduce overfitting: shallower trees, higher min_child_weight, stronger L2.
        _small = n_samples < 500
        base_params: dict = {
            "n_estimators": 100 if _small else 200,
            "max_depth": 3 if _small else 5,
            "learning_rate": 0.05,
            "subsample": 0.8,
            "colsample_bytree": 0.8,
            "min_child_weight": 5 if _small else 1,
            "reg_lambda": 10.0 if _small else 1.0,  # L2 regularisation
            "reg_alpha": 0.1 if _small else 0.0,    # L1 regularisation
        }
        if _small:
            logger.info(
                "[XGBoost] small-dataset regularisation applied — "
                "max_depth=3 min_child_weight=5 reg_lambda=10 n_estimators=100"
            )

        # ── Hyperparameter tuning (env-gated) ─────────────────────────────── #
        best_params: dict = {}
        if tune_hyperparams:
            n_iter = int(os.getenv("CHURN_TUNE_ITER", "20"))
            param_space = {
                "n_estimators": [100, 200, 300, 500],
                "max_depth": [3, 4, 5, 6, 7],
                "learning_rate": [0.01, 0.05, 0.1, 0.2],
                "subsample": [0.7, 0.8, 0.9, 1.0],
                "colsample_bytree": [0.6, 0.7, 0.8, 1.0],
                "min_child_weight": [1, 3, 5],
                "gamma": [0, 0.1, 0.2, 0.3],
            }
            base_clf = XGBClassifier(
                scale_pos_weight=scale_pos_weight,
                eval_metric="auc",
                use_label_encoder=False,
                random_state=42,
                n_jobs=-1,
                verbosity=0,
            )
            t_tune = time.time()
            logger.info(
                "[XGBoost] hyperparameter search starting — n_iter=%d cv=3 scoring=roc_auc",
                n_iter,
            )
            search = RandomizedSearchCV(
                estimator=base_clf,
                param_distributions=param_space,
                n_iter=n_iter,
                cv=3,
                scoring="roc_auc",
                n_jobs=-1,
                random_state=42,
                refit=False,
            )
            search.fit(X_train_fit, y_train_fit)
            best_params = search.best_params_
            logger.info(
                "[XGBoost] hyperparameter search complete — best_roc_auc=%.4f "
                "elapsed=%.1fs best_params=%s",
                search.best_score_, time.time() - t_tune, best_params,
            )
        else:
            logger.info(
                "[XGBoost] hyperparameter tuning skipped "
                "(set CHURN_TUNE_HYPERPARAMS=true to enable)"
            )

        # Merge: base defaults → tuned overrides → fixed training keys
        final_params: dict = {
            **base_params,
            **best_params,
            "scale_pos_weight": scale_pos_weight,
            "eval_metric": "auc",
            "use_label_encoder": False,
            "random_state": 42,
            "n_jobs": -1,
            "verbosity": 0,
        }

        # ── StratifiedKFold CV on training split (no leakage) ────────────── #
        cv_aucs: list[float] = []
        cv_f1s: list[float] = []
        skf = StratifiedKFold(n_splits=n_cv_folds, shuffle=True, random_state=42)
        t_cv = time.time()
        logger.info(
            "[XGBoost] starting %d-fold StratifiedKFold CV on training split (%d samples)",
            n_cv_folds, len(X_train),
        )
        for fold_idx, (tr_idx, val_idx) in enumerate(skf.split(X_train, y_train)):
            X_f_tr, y_f_tr = X_train[tr_idx], y_train[tr_idx]
            X_f_val, y_f_val = X_train[val_idx], y_train[val_idx]

            # Apply SMOTE inside each fold to prevent data leakage
            if smote_applied:
                try:
                    from imblearn.over_sampling import SMOTE as _SMOTE
                    n_min_fold = int(y_f_tr.sum())
                    if n_min_fold >= 2:
                        k = min(5, n_min_fold - 1)
                        X_f_tr, y_f_tr = _SMOTE(
                            random_state=42, k_neighbors=k
                        ).fit_resample(X_f_tr, y_f_tr)
                except Exception:
                    pass

            fold_clf = XGBClassifier(**final_params)
            fold_clf.fit(X_f_tr, y_f_tr)
            fold_proba = fold_clf.predict_proba(X_f_val)[:, 1]

            try:
                fold_auc = float(roc_auc_score(y_f_val, fold_proba))
            except Exception:
                fold_auc = 0.0
            fold_f1 = float(
                f1_score(y_f_val, (fold_proba >= 0.5).astype(int), zero_division=0)
            )
            cv_aucs.append(fold_auc)
            cv_f1s.append(fold_f1)
            logger.debug(
                "[XGBoost] CV fold %d/%d — auc=%.4f  f1=%.4f",
                fold_idx + 1, n_cv_folds, fold_auc, fold_f1,
            )

        cv_auc_mean = float(np.mean(cv_aucs))
        cv_auc_std = float(np.std(cv_aucs))
        cv_f1_mean = float(np.mean(cv_f1s))
        cv_f1_std = float(np.std(cv_f1s))
        logger.info(
            "[XGBoost] CV complete — roc_auc=%.4f±%.4f  f1=%.4f±%.4f  elapsed=%.1fs",
            cv_auc_mean, cv_auc_std, cv_f1_mean, cv_f1_std, time.time() - t_cv,
        )

        # ── Final model fit on full training split ────────────────────────── #
        self._model = XGBClassifier(**final_params)
        t_fit = time.time()
        logger.info(
            "[XGBoost] final fit() starting — train_samples=%d (SMOTE=%s)",
            len(X_train_fit), smote_applied,
        )
        self._model.fit(X_train_fit, y_train_fit)
        logger.info("[XGBoost] final fit() complete — elapsed=%.1fs", time.time() - t_fit)

        # ── Optimal threshold via precision-recall curve ──────────────────── #
        test_probas = self.predict_proba(X_test)
        optimal_threshold = 0.5
        try:
            prec_arr, rec_arr, thresh_arr = precision_recall_curve(y_test, test_probas)
            denom = prec_arr[:-1] + rec_arr[:-1]
            f1_arr = np.where(
                denom > 0,
                2.0 * prec_arr[:-1] * rec_arr[:-1] / denom,
                0.0,
            )
            best_idx = int(np.argmax(f1_arr))
            optimal_threshold = float(np.clip(thresh_arr[best_idx], 0.01, 0.99))
            logger.info(
                "[XGBoost] optimal_threshold=%.4f (maximises F1=%.4f at PR-curve idx=%d)",
                optimal_threshold, f1_arr[best_idx], best_idx,
            )
        except Exception:
            logger.warning("[XGBoost] threshold optimisation failed — using default 0.5")

        # ── Final evaluation metrics at optimal threshold ─────────────────── #
        from sklearn.metrics import confusion_matrix as _cm_fn, classification_report as _cr_fn

        try:
            final_auc = float(roc_auc_score(y_test, test_probas))
        except Exception:
            final_auc = 0.0
        opt_preds = (test_probas >= optimal_threshold).astype(int)
        final_acc = float(accuracy_score(y_test, opt_preds))
        final_prec = float(precision_score(y_test, opt_preds, zero_division=0))
        final_rec = float(recall_score(y_test, opt_preds, zero_division=0))
        final_f1 = float(f1_score(y_test, opt_preds, zero_division=0))
        logger.info(
            "[XGBoost] test evaluation — accuracy=%.3f precision=%.3f recall=%.3f "
            "f1=%.3f roc_auc=%.3f (threshold=%.4f)",
            final_acc, final_prec, final_rec, final_f1, final_auc, optimal_threshold,
        )

        # ── Perfect-metrics guard ──────────────────────────────────────── #
        _suspicious = (final_acc >= 0.99 or final_auc >= 0.99) and n_samples < 500
        if _suspicious:
            logger.warning(
                "[XGBoost] SUSPICIOUSLY PERFECT METRICS DETECTED — "
                "accuracy=%.3f roc_auc=%.3f on only %d samples (%d test). "
                "Likely causes: (1) label generator uses the same features as the "
                "model (feature leakage), (2) dataset too small to detect overfitting, "
                "(3) training/test sets overlap. Review churn_simulator.py and "
                "confirm labels are derived from held-out signals.",
                final_acc, final_auc, n_samples, len(y_test),
            )

        # ── Confusion matrix ─────────────────────────────────────────────── #
        confusion_matrix: list = []
        try:
            cm_arr = _cm_fn(y_test, opt_preds)
            confusion_matrix = cm_arr.tolist()
            tn, fp, fn, tp = (
                int(cm_arr[0, 0]), int(cm_arr[0, 1]),
                int(cm_arr[1, 0]), int(cm_arr[1, 1]),
            )
            sensitivity = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0
            logger.info(
                "[XGBoost] confusion matrix (threshold=%.4f) ——\n"
                "              Predicted 0   Predicted 1\n"
                "  Actual 0  :  TN=%-6d   FP=%-6d\n"
                "  Actual 1  :  FN=%-6d   TP=%-6d\n"
                "  sensitivity(recall)=%.4f  specificity=%.4f",
                optimal_threshold, tn, fp, fn, tp, sensitivity, specificity,
            )
        except Exception:
            logger.warning("[XGBoost] confusion matrix generation failed")

        # ── Classification report ─────────────────────────────────────────── #
        classification_report_dict: dict = {}
        try:
            classification_report_dict = _cr_fn(
                y_test, opt_preds,
                target_names=["no_churn", "churn"],
                output_dict=True,
                zero_division=0,
            )
            cr_text = _cr_fn(
                y_test, opt_preds,
                target_names=["no_churn", "churn"],
                zero_division=0,
            )
            logger.info(
                "[XGBoost] classification report (threshold=%.4f):\n%s",
                optimal_threshold, cr_text,
            )
        except Exception:
            logger.warning("[XGBoost] classification report generation failed")

        # ── Feature importances + ranked report ───────────────────────────── #
        feature_importances = self.get_feature_importances()
        if feature_importances:
            ranked = sorted(
                feature_importances.items(), key=lambda kv: kv[1], reverse=True
            )
            report_lines = [
                f"  {i + 1:2d}. {name:<35s} {score:.4f}"
                for i, (name, score) in enumerate(ranked)
            ]
            logger.info(
                "[XGBoost] feature importance report (%d features):\n%s",
                len(ranked), "\n".join(report_lines),
            )

        # ── Assemble TrainMetrics ─────────────────────────────────────────── #
        smote_note = "+SMOTE" if smote_applied else ""
        tune_note = (
            f"+tuned(n={os.getenv('CHURN_TUNE_ITER', '20')})" if tune_hyperparams else ""
        )
        metrics = TrainMetrics(
            accuracy=final_acc,
            precision=final_prec,
            recall=final_rec,
            f1=final_f1,
            roc_auc=final_auc,
            training_samples=len(X_train),
            feature_count=X.shape[1],
            notes=(
                f"XGBoost{smote_note}{tune_note}; "
                f"neg/pos={scale_pos_weight:.1f}; "
                f"{n_cv_folds}-fold CV AUC={cv_auc_mean:.4f}±{cv_auc_std:.4f}; "
                f"thresh={optimal_threshold:.4f}"
            ),
            cv_roc_auc_mean=cv_auc_mean,
            cv_roc_auc_std=cv_auc_std,
            cv_f1_mean=cv_f1_mean,
            cv_f1_std=cv_f1_std,
            optimal_threshold=optimal_threshold,
            feature_importances=feature_importances,
            class_distribution={"pos": pos, "neg": neg},
            confusion_matrix=confusion_matrix,
            classification_report_dict=classification_report_dict,
        )
        logger.info(
            "[XGBoost] training summary — "
            "acc=%.3f prec=%.3f rec=%.3f f1=%.3f auc=%.3f | "
            "cv_auc=%.4f±%.4f cv_f1=%.4f±%.4f | "
            "optimal_threshold=%.4f | total_elapsed=%.1fs",
            metrics.accuracy, metrics.precision, metrics.recall,
            metrics.f1, metrics.roc_auc,
            metrics.cv_roc_auc_mean, metrics.cv_roc_auc_std,
            metrics.cv_f1_mean, metrics.cv_f1_std,
            metrics.optimal_threshold,
            time.time() - t_total,
        )
        return metrics

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        if self._model is None:
            raise RuntimeError("Model not trained. Call train() first.")
        probas = self._model.predict_proba(X)
        return probas[:, 1] if probas.ndim > 1 else probas

    def get_feature_importances(self) -> dict[str, float]:
        if self._model is None:
            return {}
        scores = self._model.feature_importances_
        total = scores.sum() or 1.0
        return {
            name: round(float(scores[i]) / total, 4)
            for i, name in enumerate(self._feature_names)
        }

    def get_booster(self) -> Any:
        if self._model is None:
            raise RuntimeError("Model not trained.")
        return self._model.get_booster()

    def is_fitted(self) -> bool:
        return self._model is not None
