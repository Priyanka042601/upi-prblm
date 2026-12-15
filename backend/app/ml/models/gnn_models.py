"""PyTorch Geometric GraphSAGE and GAT architectures for mule account detection."""

from __future__ import annotations

from typing import Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch_geometric.nn import GATConv, SAGEConv


class MuleGraphSAGE(nn.Module):
    """Inductive GraphSAGE classifier with residual projection and node embeddings."""

    def __init__(self, in_channels: int, hidden_channels: int = 64, dropout: float = 0.25):
        super().__init__()
        self.conv1 = SAGEConv(in_channels, hidden_channels, aggr="mean")
        self.norm1 = nn.LayerNorm(hidden_channels)
        self.conv2 = SAGEConv(hidden_channels, hidden_channels, aggr="mean")
        self.norm2 = nn.LayerNorm(hidden_channels)
        self.conv3 = SAGEConv(hidden_channels, hidden_channels // 2, aggr="mean")
        self.norm3 = nn.LayerNorm(hidden_channels // 2)
        self.skip_proj = nn.Linear(in_channels, hidden_channels // 2)
        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(hidden_channels // 2, 1)

    def encode(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        h = self.conv1(x, edge_index)
        h = F.gelu(self.norm1(h))
        h = self.dropout(h)

        h = self.conv2(h, edge_index)
        h = F.gelu(self.norm2(h))
        h = self.dropout(h)

        h = self.conv3(h, edge_index)
        h = F.gelu(self.norm3(h))
        embeddings = h + self.skip_proj(x)
        return embeddings

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        embeddings = self.encode(x, edge_index)
        logits = self.classifier(embeddings).squeeze(-1)
        return logits, embeddings


class MuleGAT(nn.Module):
    """Graph Attention Network comparator for neighborhood attention weighting."""

    def __init__(self, in_channels: int, hidden_channels: int = 32, heads: int = 4, dropout: float = 0.25):
        super().__init__()
        self.gat1 = GATConv(in_channels, hidden_channels, heads=heads, dropout=dropout)
        self.norm1 = nn.LayerNorm(hidden_channels * heads)
        self.gat2 = GATConv(hidden_channels * heads, hidden_channels, heads=1, concat=False, dropout=dropout)
        self.norm2 = nn.LayerNorm(hidden_channels)
        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(hidden_channels, 1)

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        h = self.gat1(x, edge_index)
        h = F.elu(self.norm1(h))
        h = self.dropout(h)
        emb = F.elu(self.norm2(self.gat2(h, edge_index)))
        logits = self.classifier(emb).squeeze(-1)
        return logits, emb
