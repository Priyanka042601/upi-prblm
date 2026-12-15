"""Constructs NetworkX and PyTorch Geometric graph objects from payment data."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import networkx as nx
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
import torch
from torch_geometric.data import Data

from app.ml.preprocessing.features import EDGE_FEATURE_COLUMNS, NODE_FEATURE_COLUMNS


def build_networkx_graph(accounts_df: pd.DataFrame, transactions_df: pd.DataFrame) -> nx.DiGraph:
    """Build an aggregated directed graph for structural network analysis."""
    G = nx.DiGraph()
    for row in accounts_df.itertuples(index=False):
        G.add_node(
            row.account_id,
            holder_name=getattr(row, "holder_name", row.account_id),
            account_type=getattr(row, "account_type", "savings"),
        )

    for row in transactions_df.itertuples(index=False):
        u = row.sender_account_id
        v = row.receiver_account_id
        amt = float(row.amount)
        if G.has_edge(u, v):
            G[u][v]["total_amount"] += amt
            G[u][v]["tx_count"] += 1
            G[u][v]["transaction_ids"].append(row.transaction_id)
        else:
            G.add_edge(
                u,
                v,
                total_amount=amt,
                tx_count=1,
                transaction_ids=[row.transaction_id],
            )
    return G


def build_pyg_data(
    accounts_df: pd.DataFrame,
    node_features_df: pd.DataFrame,
    edge_features_df: pd.DataFrame,
    scaler: Optional[StandardScaler] = None,
    fit_scaler: bool = False,
) -> Tuple[Data, StandardScaler, List[str], Dict[str, int]]:
    """Build PyTorch Geometric Data object with normalized node and edge tensors."""
    merged = accounts_df[["account_id", "ground_truth_is_mule"]].merge(
        node_features_df, on="account_id", how="left"
    )
    merged[NODE_FEATURE_COLUMNS] = merged[NODE_FEATURE_COLUMNS].fillna(0.0)

    account_ids = merged["account_id"].tolist()
    id_to_idx = {acc_id: idx for idx, acc_id in enumerate(account_ids)}

    x_raw = merged[NODE_FEATURE_COLUMNS].to_numpy(dtype=np.float32)
    # Apply log1p stabilization to heavy-tailed monetary/count features
    heavy_cols = [0, 1, 2, 3, 4, 11]
    x_proc = x_raw.copy()
    x_proc[:, heavy_cols] = np.log1p(np.maximum(0.0, x_proc[:, heavy_cols]))

    if scaler is None:
        scaler = StandardScaler()
    if fit_scaler:
        x_scaled = scaler.fit_transform(x_proc)
    else:
        x_scaled = scaler.transform(x_proc)

    x_tensor = torch.tensor(x_scaled, dtype=torch.float32)
    y_tensor = torch.tensor(merged["ground_truth_is_mule"].astype(int).to_numpy(), dtype=torch.float32)

    src_indices: List[int] = []
    dst_indices: List[int] = []
    valid_edge_rows: List[int] = []

    for i, row in enumerate(edge_features_df.itertuples(index=False)):
        s_idx = id_to_idx.get(row.sender_account_id)
        d_idx = id_to_idx.get(row.receiver_account_id)
        if s_idx is not None and d_idx is not None:
            src_indices.append(s_idx)
            dst_indices.append(d_idx)
            valid_edge_rows.append(i)

    if src_indices:
        edge_index = torch.tensor([src_indices, dst_indices], dtype=torch.long)
        edge_attr_np = edge_features_df.iloc[valid_edge_rows][EDGE_FEATURE_COLUMNS].to_numpy(dtype=np.float32)
        edge_attr = torch.tensor(edge_attr_np, dtype=torch.float32)
    else:
        edge_index = torch.empty((2, 0), dtype=torch.long)
        edge_attr = torch.empty((0, len(EDGE_FEATURE_COLUMNS)), dtype=torch.float32)

    data = Data(x=x_tensor, edge_index=edge_index, edge_attr=edge_attr, y=y_tensor)
    return data, scaler, account_ids, id_to_idx
