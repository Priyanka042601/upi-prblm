"""Model evaluation utilities prioritizing imbalanced fraud metrics."""

from __future__ import annotations

from typing import Any, Dict

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


def evaluate_binary_predictions(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float = 0.5,
) -> Dict[str, Any]:
    """Compute Precision, Recall, F1, FPR, PR-AUC, ROC-AUC, and confusion matrix."""
    y_true_int = np.asarray(y_true, dtype=int)
    y_prob_arr = np.asarray(y_prob, dtype=float)
    y_pred = (y_prob_arr >= threshold).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_true_int, y_pred, labels=[0, 1]).ravel()
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0

    has_both_classes = len(np.unique(y_true_int)) > 1
    pr_auc = float(average_precision_score(y_true_int, y_prob_arr)) if has_both_classes else 0.0
    roc_auc = float(roc_auc_score(y_true_int, y_prob_arr)) if has_both_classes else 0.0

    return {
        "precision": round(float(precision_score(y_true_int, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true_int, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true_int, y_pred, zero_division=0)), 4),
        "false_positive_rate": round(fpr, 4),
        "pr_auc": round(pr_auc, 4),
        "roc_auc": round(roc_auc, 4),
        "confusion_matrix": {
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        },
        "threshold": float(threshold),
        "support_positive": int(np.sum(y_true_int == 1)),
        "support_negative": int(np.sum(y_true_int == 0)),
    }
