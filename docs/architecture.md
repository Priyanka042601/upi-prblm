# MuleShield AI — Technical Architecture & Design Notes

## 1. System Architecture
MuleShield AI uses a clean, modular monolithic backend (FastAPI + SQLAlchemy) paired with an offline-trained PyTorch Geometric GNN inference service and a Flutter Android investigator client.

```
Flutter Mobile App (Riverpod + GoRouter + Dio + FL Chart + CustomPainter Graph)
        │  HTTPS / REST + WebSocket (/ws/live)
        ▼
FastAPI Modular Monolith
  ├── auth_router        (JWT + RBAC: admin, investigator)
  ├── dashboard_router   (KPIs, daily trends, offline benchmark metrics)
  ├── transactions_router (Ledger queries, batch & live synthetic simulator)
  ├── accounts_router    (Account investigation & counterparty graph stats)
  ├── fraud_router       (GraphSAGE scoring trigger & alert management)
  ├── graph_router       (Interactive network payload & mule ring clusters)
  ├── tracing_router     (Observed multi-hop flows vs inferred clusters)
  ├── cases_router       (Cases, notes, investigator assignment, audit logs)
  └── notifications_router (In-app + optional Firebase Cloud Messaging)
        │
        ├── PostgreSQL / SQLite (Normalized 10-table schema + Alembic)
        └── Offline ML Pipeline (PyTorch Geometric GraphSAGE/GAT, XGBoost, LogReg)
```

## 2. Leakage-Free Machine Learning Pipeline
- **Ground truth isolation**: `accounts.ground_truth_is_mule` and `transactions.ground_truth_is_fraud` are never fed into feature vectors or model inputs.
- **Disjoint inductive split**: Accounts are stratified into 60% train / 20% validation / 20% test. Message-passing training edges are restricted to non-test accounts, and `StandardScaler` is fit exclusively on the training partition.
- **Time-aware feature engineering**: `compute_node_and_edge_features(..., cutoff_time=...)` filters out any transactions occurring after the cutoff timestamp.
- **Class imbalance**: Handled via `pos_weight` in `BCEWithLogitsLoss`, `scale_pos_weight` in XGBoost, and `class_weight="balanced"` in Logistic Regression.
- **Evaluation**: Evaluated using Precision, Recall, F1-Score, False Positive Rate, PR-AUC, ROC-AUC, and confusion matrix.

## 3. Mule Ring Detection & Explainability
- **Mule Rings**: Detected via `networkx.connected_components` (and greedy modularity refinement for large components) over the subgraph of nodes exceeding the risk threshold.
- **Explainable Risk Indicators**: Derived strictly from observed node/edge features (`in_degree`, `passthrough_ratio`, `avg_forwarding_delay_sec`, `night_tx_fraction`) and flagged neighbor counts. Predictions are explicitly marked as risk indicators for investigator triage rather than legal proof of fraud.

## 4. Synthetic Data Disclaimer
All accounts (`ACC-1001`, synthetic UPI handles, IFSC prefixes `SYN000...`) and transactions (`SYN-UPI-...`) are generated deterministically by `SyntheticUPISimulator`. The system does not connect to NPCI/UPI rails or real banking systems.
