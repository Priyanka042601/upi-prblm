"""Network-level mule ring detection via suspicious subgraph & community analysis."""

from __future__ import annotations

from typing import Any, Dict, List

import networkx as nx


def detect_mule_rings(
    graph: nx.DiGraph,
    account_risks: Dict[str, float],
    risk_threshold: float = 0.65,
    min_ring_size: int = 2,
) -> List[Dict[str, Any]]:
    """Identify connected groups of suspicious accounts beyond node-level classification."""
    suspicious_nodes = {
        acc_id for acc_id, prob in account_risks.items() if prob >= risk_threshold and acc_id in graph
    }
    if not suspicious_nodes:
        return []

    sub = graph.subgraph(suspicious_nodes).copy()
    undirected = sub.to_undirected()

    rings: List[Dict[str, Any]] = []
    components = sorted(nx.connected_components(undirected), key=lambda c: (-len(c), sorted(c)[0]))

    ring_idx = 1
    for comp in components:
        if len(comp) < min_ring_size:
            continue

        # If a component is very large, refine with greedy modularity communities
        if len(comp) >= 8:
            sub_u = undirected.subgraph(comp)
            communities = list(nx.community.greedy_modularity_communities(sub_u))
            groups = [sorted(c) for c in communities if len(c) >= min_ring_size]
            if not groups:
                groups = [sorted(comp)]
        else:
            groups = [sorted(comp)]

        for members in groups:
            member_set = set(members)
            tx_ids: List[str] = []
            agg_amount = 0.0
            internal_edges = 0
            for u, v, data in sub.edges(data=True):
                if u in member_set and v in member_set:
                    internal_edges += 1
                    agg_amount += float(data.get("total_amount", 0.0))
                    tx_ids.extend(data.get("transaction_ids", []))

            avg_risk = sum(account_risks.get(m, 0.0) for m in members) / len(members)
            has_cycle = False
            try:
                sub_dir = sub.subgraph(members)
                has_cycle = not nx.is_directed_acyclic_graph(sub_dir)
            except Exception:
                has_cycle = False

            indicators = [
                f"{len(members)} connected suspicious accounts",
                f"{internal_edges} directed transfer corridor(s) totaling INR {agg_amount:,.0f}",
            ]
            if has_cycle:
                indicators.append("Circular money transfer cycle detected")
            if avg_risk >= 0.80:
                indicators.append("High mean model risk concentration (>= 80%)")

            rings.append(
                {
                    "ring_id": f"MULE-RING-{ring_idx:03d}",
                    "account_count": len(members),
                    "account_ids": members,
                    "transaction_ids": tx_ids[:200],
                    "aggregate_amount": round(agg_amount, 2),
                    "average_risk_score": round(avg_risk * 100.0, 2),
                    "risk_indicators": indicators,
                    "detection_method": "graphsage+connected_components",
                    "status": "suspected",
                }
            )
            ring_idx += 1

    return rings
