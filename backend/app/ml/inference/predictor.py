"""Offline-trained inference service loading GraphSAGE & preprocessing artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
import torch

from app.ml.graph_builder.pyg_graph import build_networkx_graph, build_pyg_data
from app.ml.inference.explainer import build_account_explanation
from app.ml.inference.ring_detector import detect_mule_rings
from app.ml.models.gnn_models import MuleGraphSAGE
from app.ml.preprocessing.features import NODE_FEATURE_COLUMNS, compute_node_and_edge_features
from app.ml.training.train_pipeline import MODEL_VERSION, run_training_pipeline


def classify_risk_band(prob: float) -> str:
    if prob >= 0.85:
        return "Critical"
    if prob >= 0.65:
        return "High"
    if prob >= 0.40:
        return "Medium"
    return "Low"


class FraudInferenceService:
    """Loads saved GraphSAGE weights and scaler to run batch or incremental scoring."""

    def __init__(self, artifacts_dir: str | Path):
        self.artifacts_dir = Path(artifacts_dir)
        self.model: Optional[MuleGraphSAGE] = None
        self.scaler = None
        self.model_version = MODEL_VERSION
        self._load_or_train()

    def _load_or_train(self) -> None:
        model_path = self.artifacts_dir / "graphsage_model.pt"
        scaler_path = self.artifacts_dir / "scaler.joblib"
        if not model_path.exists() or not scaler_path.exists():
            run_training_pipeline(self.artifacts_dir)

        self.scaler = joblib.load(scaler_path)
        self.model = MuleGraphSAGE(in_channels=len(NODE_FEATURE_COLUMNS), hidden_channels=64, dropout=0.25)
        state = torch.load(model_path, map_location="cpu", weights_only=True)
        self.model.load_state_dict(state)
        self.model.eval()

    def get_evaluation_report(self) -> Dict[str, Any]:
        report_path = self.artifacts_dir / "evaluation_report.json"
        if report_path.exists():
            return json.loads(report_path.read_text(encoding="utf-8"))
        return {}

    def score_network(
        self,
        accounts_df: pd.DataFrame,
        transactions_df: pd.DataFrame,
        risk_threshold: float = 0.65,
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Run GraphSAGE inference, explainability, and mule ring detection."""
        if len(accounts_df) == 0:
            return [], []

        if self.model is None or self.scaler is None:
            self._load_or_train()

        node_feat_df, edge_feat_df = compute_node_and_edge_features(accounts_df, transactions_df)
        data, _, account_ids, _ = build_pyg_data(
            accounts_df,
            node_feat_df,
            edge_feat_df,
            scaler=self.scaler,
            fit_scaler=False,
        )

        assert self.model is not None
        self.model.eval()
        with torch.no_grad():
            logits, _ = self.model(data.x, data.edge_index)
            probs = torch.sigmoid(logits).cpu().numpy()

        nx_graph = build_networkx_graph(accounts_df, transactions_df)
        account_risks: Dict[str, float] = {
            acc_id: float(np.clip(probs[idx], 0.0, 1.0))
            for idx, acc_id in enumerate(account_ids)
        }

        feat_lookup = node_feat_df.set_index("account_id").to_dict(orient="index")
        predictions: List[Dict[str, Any]] = []
        for acc_id in account_ids:
            prob = account_risks[acc_id]
            feat_map = {k: float(v) for k, v in feat_lookup.get(acc_id, {}).items()}
            explanation = build_account_explanation(
                account_id=acc_id,
                features=feat_map,
                risk_probability=prob,
                graph=nx_graph,
                account_risks=account_risks,
                risk_threshold=risk_threshold,
            )
            predictions.append(
                {
                    "account_id": acc_id,
                    "model_version": self.model_version,
                    "model_type": "graphsage",
                    "risk_probability": round(prob, 4),
                    "risk_score": int(round(prob * 100)),
                    "classification": classify_risk_band(prob),
                    "supporting_evidence": explanation,
                    "feature_snapshot": feat_map,
                }
            )

        rings = detect_mule_rings(
            graph=nx_graph,
            account_risks=account_risks,
            risk_threshold=risk_threshold,
            min_ring_size=2,
        )
        return predictions, rings
