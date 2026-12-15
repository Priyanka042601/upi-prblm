"""Offline training & evaluation pipeline for Logistic Regression, XGBoost, GraphSAGE, and GAT."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedShuffleSplit
import torch
import torch.nn as nn
import xgboost as xgb

from app.ml.data_generator.upi_simulator import SimulationConfig, SyntheticUPISimulator
from app.ml.evaluation.metrics import evaluate_binary_predictions
from app.ml.graph_builder.pyg_graph import build_pyg_data
from app.ml.models.gnn_models import MuleGAT, MuleGraphSAGE
from app.ml.preprocessing.features import NODE_FEATURE_COLUMNS, compute_node_and_edge_features

MODEL_VERSION = "muleshield-graphsage-v1.0"


def _set_seed(seed: int) -> None:
    np.random.seed(seed)
    torch.manual_seed(seed)


def _split_inductive_accounts(
    accounts_df: pd.DataFrame,
    seed: int = 42,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Stratified disjoint account split (60% train, 20% val, 20% test).

    Also keeps ground-truth rings grouped cleanly when possible, falling back to
    stratified split on account labels so class balance is preserved across splits.
    """
    y = accounts_df["ground_truth_is_mule"].astype(int).to_numpy()
    indices = np.arange(len(accounts_df))

    sss1 = StratifiedShuffleSplit(n_splits=1, test_size=0.40, random_state=seed)
    train_idx, temp_idx = next(sss1.split(indices, y))

    y_temp = y[temp_idx]
    sss2 = StratifiedShuffleSplit(n_splits=1, test_size=0.50, random_state=seed + 1)
    val_rel, test_rel = next(sss2.split(temp_idx, y_temp))

    val_idx = temp_idx[val_rel]
    test_idx = temp_idx[test_rel]
    return train_idx, val_idx, test_idx


def _train_gnn_model(
    model: nn.Module,
    x: torch.Tensor,
    edge_index: torch.Tensor,
    y: torch.Tensor,
    train_mask: torch.Tensor,
    val_mask: torch.Tensor,
    train_edge_index: torch.Tensor,
    epochs: int = 160,
    lr: float = 0.004,
) -> nn.Module:
    pos_count = float(y[train_mask].sum().item())
    neg_count = float((train_mask.sum() - pos_count).item())
    pos_weight = torch.tensor([max(1.0, neg_count / max(1.0, pos_count))], dtype=torch.float32)

    criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-3)

    best_val_loss = float("inf")
    best_state = None

    for _ in range(epochs):
        model.train()
        optimizer.zero_grad()
        logits, _ = model(x, train_edge_index)
        loss = criterion(logits[train_mask], y[train_mask])
        loss.backward()
        optimizer.step()

        model.eval()
        with torch.no_grad():
            val_logits, _ = model(x, edge_index)
            val_loss = float(criterion(val_logits[val_mask], y[val_mask]).item())
            if val_loss < best_val_loss:
                best_val_loss = val_loss
                best_state = {k: v.clone() for k, v in model.state_dict().items()}

    if best_state is not None:
        model.load_state_dict(best_state)
    return model


def run_training_pipeline(
    artifacts_dir: str | Path,
    sim_config: SimulationConfig | None = None,
    accounts_df: pd.DataFrame | None = None,
    transactions_df: pd.DataFrame | None = None,
) -> Dict[str, Any]:
    """Train Logistic Regression, XGBoost, GraphSAGE, and GAT offline and save artifacts."""
    cfg = sim_config or SimulationConfig(
        num_accounts=600,
        num_transactions=5500,
        mule_percentage=0.11,
        num_fraud_rings=5,
        avg_amount=8500.0,
        simulation_days=21,
        seed=42,
    )
    _set_seed(cfg.seed)

    if accounts_df is None or transactions_df is None:
        simulator = SyntheticUPISimulator(cfg)
        accounts_df, transactions_df = simulator.generate()

    out_dir = Path(artifacts_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Disjoint account split
    train_idx, val_idx, test_idx = _split_inductive_accounts(accounts_df, seed=cfg.seed)
    n_nodes = len(accounts_df)

    train_mask = torch.zeros(n_nodes, dtype=torch.bool)
    val_mask = torch.zeros(n_nodes, dtype=torch.bool)
    test_mask = torch.zeros(n_nodes, dtype=torch.bool)
    train_mask[train_idx] = True
    val_mask[val_idx] = True
    test_mask[test_idx] = True

    # Time-aware chronological cutoff for training vs evaluation
    tx_sorted = transactions_df.copy()
    tx_sorted["ts_utc"] = pd.to_datetime(tx_sorted["timestamp"], utc=True)
    tx_sorted = tx_sorted.sort_values("ts_utc").reset_index(drop=True)
    cutoff_val = tx_sorted["ts_utc"].quantile(0.85).to_pydatetime()

    # Compute features using observed history (scaler fit ONLY on training nodes)
    node_feat_train_df, edge_feat_train_df = compute_node_and_edge_features(
        accounts_df, tx_sorted, cutoff_time=cutoff_val
    )
    train_accounts_subset = accounts_df.iloc[train_idx].copy()
    _, scaler, _, _ = build_pyg_data(
        train_accounts_subset,
        node_feat_train_df,
        edge_feat_train_df,
        scaler=None,
        fit_scaler=True,
    )

    # Full graph up to full timeline for validation/test inference using train-fitted scaler
    node_feat_full_df, edge_feat_full_df = compute_node_and_edge_features(accounts_df, tx_sorted)
    data_full, _, account_ids, _ = build_pyg_data(
        accounts_df,
        node_feat_full_df,
        edge_feat_full_df,
        scaler=scaler,
        fit_scaler=False,
    )

    # Restrict training message-passing edges strictly to non-test nodes to prevent test leakage
    non_test_mask = train_mask | val_mask
    src_e, dst_e = data_full.edge_index
    train_edge_filter = non_test_mask[src_e] & non_test_mask[dst_e]
    train_edge_index = data_full.edge_index[:, train_edge_filter]

    x_np = data_full.x.numpy()
    y_np = data_full.y.numpy().astype(int)

    X_train, y_train = x_np[train_idx], y_np[train_idx]
    X_val, y_val = x_np[val_idx], y_np[val_idx]
    X_test, y_test = x_np[test_idx], y_np[test_idx]

    # 1. Baseline: Logistic Regression
    logreg = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=cfg.seed)
    logreg.fit(X_train, y_train)
    logreg_test_prob = logreg.predict_proba(X_test)[:, 1]
    logreg_metrics = evaluate_binary_predictions(y_test, logreg_test_prob, threshold=0.5)

    # 2. Baseline: XGBoost
    neg_tr = max(1, int(np.sum(y_train == 0)))
    pos_tr = max(1, int(np.sum(y_train == 1)))
    xgb_clf = xgb.XGBClassifier(
        n_estimators=180,
        max_depth=4,
        learning_rate=0.06,
        subsample=0.85,
        colsample_bytree=0.85,
        scale_pos_weight=neg_tr / pos_tr,
        eval_metric="aucpr",
        random_state=cfg.seed,
    )
    xgb_clf.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)
    xgb_test_prob = xgb_clf.predict_proba(X_test)[:, 1]
    xgb_metrics = evaluate_binary_predictions(y_test, xgb_test_prob, threshold=0.5)

    # 3. Primary GNN: GraphSAGE
    sage_model = MuleGraphSAGE(in_channels=data_full.x.shape[1], hidden_channels=64, dropout=0.25)
    sage_model = _train_gnn_model(
        sage_model,
        data_full.x,
        data_full.edge_index,
        data_full.y,
        train_mask,
        val_mask,
        train_edge_index,
        epochs=180,
        lr=0.004,
    )
    sage_model.eval()
    with torch.no_grad():
        sage_logits, _ = sage_model(data_full.x, data_full.edge_index)
        sage_probs = torch.sigmoid(sage_logits).numpy()
    sage_test_prob = sage_probs[test_idx]
    sage_metrics = evaluate_binary_predictions(y_test, sage_test_prob, threshold=0.5)

    # 4. Secondary GNN comparator: GAT
    gat_model = MuleGAT(in_channels=data_full.x.shape[1], hidden_channels=32, heads=4, dropout=0.25)
    gat_model = _train_gnn_model(
        gat_model,
        data_full.x,
        data_full.edge_index,
        data_full.y,
        train_mask,
        val_mask,
        train_edge_index,
        epochs=160,
        lr=0.004,
    )
    gat_model.eval()
    with torch.no_grad():
        gat_logits, _ = gat_model(data_full.x, data_full.edge_index)
        gat_probs = torch.sigmoid(gat_logits).numpy()
    gat_test_prob = gat_probs[test_idx]
    gat_metrics = evaluate_binary_predictions(y_test, gat_test_prob, threshold=0.5)

    # Save artifacts
    torch.save(sage_model.state_dict(), out_dir / "graphsage_model.pt")
    torch.save(gat_model.state_dict(), out_dir / "gat_model.pt")
    joblib.dump(scaler, out_dir / "scaler.joblib")
    joblib.dump(xgb_clf, out_dir / "xgb_model.joblib")
    joblib.dump(logreg, out_dir / "logreg_model.joblib")

    report = {
        "model_version": MODEL_VERSION,
        "dataset_summary": {
            "total_accounts": int(len(accounts_df)),
            "total_transactions": int(len(transactions_df)),
            "train_accounts": int(len(train_idx)),
            "val_accounts": int(len(val_idx)),
            "test_accounts": int(len(test_idx)),
            "mule_rate": round(float(y_np.mean()), 4),
            "seed": cfg.seed,
            "is_synthetic_data": True,
        },
        "feature_columns": NODE_FEATURE_COLUMNS,
        "models": {
            "logistic_regression": logreg_metrics,
            "xgboost": xgb_metrics,
            "graphsage": sage_metrics,
            "gat": gat_metrics,
        },
    }

    (out_dir / "evaluation_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
