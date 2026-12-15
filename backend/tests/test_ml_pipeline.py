"""Tests for feature engineering, GNN training/inference, and mule ring detection."""

from pathlib import Path

from app.ml.data_generator.upi_simulator import SimulationConfig, SyntheticUPISimulator
from app.ml.graph_builder.pyg_graph import build_networkx_graph
from app.ml.inference.predictor import FraudInferenceService
from app.ml.inference.ring_detector import detect_mule_rings
from app.ml.preprocessing.features import NODE_FEATURE_COLUMNS, compute_node_and_edge_features
from app.ml.training.train_pipeline import run_training_pipeline


def test_feature_engineering_no_future_leakage():
    cfg = SimulationConfig(num_accounts=80, num_transactions=450, mule_percentage=0.12, num_fraud_rings=2, seed=11)
    acc_df, tx_df = SyntheticUPISimulator(cfg).generate()

    cutoff = tx_df["timestamp"].median().to_pydatetime()
    node_full, _ = compute_node_and_edge_features(acc_df, tx_df)
    node_cut, edge_cut = compute_node_and_edge_features(acc_df, tx_df, cutoff_time=cutoff)

    assert list(node_full.columns) == ["account_id"] + NODE_FEATURE_COLUMNS
    assert len(node_cut) == len(acc_df)
    assert len(edge_cut) <= len(tx_df)
    assert node_cut["incoming_tx_count"].sum() <= node_full["incoming_tx_count"].sum()


def test_training_evaluation_and_inference(tmp_path: Path):
    cfg = SimulationConfig(num_accounts=150, num_transactions=1200, mule_percentage=0.14, num_fraud_rings=3, seed=21)
    acc_df, tx_df = SyntheticUPISimulator(cfg).generate()

    report = run_training_pipeline(
        artifacts_dir=tmp_path,
        sim_config=cfg,
        accounts_df=acc_df,
        transactions_df=tx_df,
    )
    assert "graphsage" in report["models"]
    assert "xgboost" in report["models"]
    assert "logistic_regression" in report["models"]
    assert report["models"]["graphsage"]["pr_auc"] > 0.4

    service = FraudInferenceService(tmp_path)
    predictions, rings = service.score_network(acc_df, tx_df, risk_threshold=0.60)
    assert len(predictions) == len(acc_df)
    assert all(0 <= p["risk_score"] <= 100 for p in predictions)
    assert all("summary" in p["supporting_evidence"] for p in predictions)
    assert isinstance(rings, list)


def test_mule_ring_detection_component_grouping():
    cfg = SimulationConfig(num_accounts=50, num_transactions=300, mule_percentage=0.20, num_fraud_rings=2, seed=9)
    acc_df, tx_df = SyntheticUPISimulator(cfg).generate()
    graph = build_networkx_graph(acc_df, tx_df)

    # Mark ground-truth ring accounts as high risk to verify ring detector groups them
    risks = {
        row.account_id: (0.92 if row.ground_truth_is_mule else 0.08)
        for row in acc_df.itertuples(index=False)
    }
    rings = detect_mule_rings(graph, risks, risk_threshold=0.65, min_ring_size=2)
    assert len(rings) >= 1
    assert all(r["account_count"] >= 2 for r in rings)
