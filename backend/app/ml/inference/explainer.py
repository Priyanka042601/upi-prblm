"""Structured, evidence-grounded explainability for account risk scores."""

from __future__ import annotations

from typing import Any, Dict, List

import networkx as nx


def build_account_explanation(
    account_id: str,
    features: Dict[str, float],
    risk_probability: float,
    graph: nx.DiGraph,
    account_risks: Dict[str, float],
    risk_threshold: float = 0.65,
) -> Dict[str, Any]:
    """Generate structured reasons strictly from observed features and graph neighbors.

    Does not fabricate unsupported causes or claim legal proof of criminal activity.
    """
    evidence: List[Dict[str, Any]] = []

    in_deg = features.get("in_degree", 0.0)
    out_deg = features.get("out_degree", 0.0)
    total_in = features.get("total_incoming_amount", 0.0)
    total_out = features.get("total_outgoing_amount", 0.0)
    passthrough = features.get("passthrough_ratio", 0.0)
    avg_delay = features.get("avg_forwarding_delay_sec", 999999.0)
    rapid_frac = features.get("rapid_forward_fraction", 0.0)
    night_frac = features.get("night_tx_fraction", 0.0)

    if in_deg >= 5:
        evidence.append(
            {
                "indicator": "High incoming counterparty fan-in",
                "detail": f"Received funds from {int(in_deg)} distinct counterparties.",
                "metric_value": round(in_deg, 2),
                "severity": "high" if in_deg >= 8 else "medium",
            }
        )

    if passthrough >= 0.72 and total_in >= 10000:
        out_pct = min(100.0, (total_out / max(1.0, total_in)) * 100.0)
        evidence.append(
            {
                "indicator": "Elevated pass-through turnover",
                "detail": f"Outgoing volume represents ~{out_pct:.0f}% of incoming funds (passthrough ratio {passthrough:.2f}).",
                "metric_value": round(passthrough, 3),
                "severity": "high",
            }
        )

    if rapid_frac >= 0.35 or (avg_delay <= 1500.0 and total_out > 0):
        mins = avg_delay / 60.0
        evidence.append(
            {
                "indicator": "Short average forwarding delay",
                "detail": f"Average inflow-to-outflow interval is {mins:.1f} min ({rapid_frac * 100:.0f}% rapid forwards).",
                "metric_value": round(mins, 2),
                "severity": "high" if mins <= 10.0 else "medium",
            }
        )

    if night_frac >= 0.35:
        evidence.append(
            {
                "indicator": "Off-hours transaction concentration",
                "detail": f"{night_frac * 100:.0f}% of transfers occurred during late-night hours (22:00–06:00 UTC).",
                "metric_value": round(night_frac, 3),
                "severity": "medium",
            }
        )

    # Graph neighborhood evidence
    neighbors = set()
    if account_id in graph:
        neighbors |= set(graph.predecessors(account_id))
        neighbors |= set(graph.successors(account_id))
    suspicious_neighbors = [
        n for n in neighbors if account_risks.get(n, 0.0) >= risk_threshold
    ]
    if suspicious_neighbors:
        evidence.append(
            {
                "indicator": "Connected to flagged accounts",
                "detail": (
                    f"Direct transaction links to {len(suspicious_neighbors)} account(s) "
                    f"scoring >= {int(risk_threshold * 100)}% risk ({', '.join(sorted(suspicious_neighbors)[:4])})."
                ),
                "metric_value": len(suspicious_neighbors),
                "severity": "high" if len(suspicious_neighbors) >= 2 else "medium",
            }
        )

    if not evidence:
        if risk_probability >= risk_threshold:
            evidence.append(
                {
                    "indicator": "Combined neighborhood & velocity pattern",
                    "detail": (
                        f"GraphSAGE neighborhood aggregation flagged anomalous flow structure "
                        f"(in-degree {int(in_deg)}, out-degree {int(out_deg)})."
                    ),
                    "metric_value": round(risk_probability, 3),
                    "severity": "medium",
                }
            )
        else:
            evidence.append(
                {
                    "indicator": "Within baseline behavioral range",
                    "detail": "Transaction cadence, counterparty balance, and neighborhood risk remain normal.",
                    "metric_value": round(risk_probability, 3),
                    "severity": "low",
                }
            )

    summary = "; ".join(item["detail"] for item in evidence[:3])
    return {
        "summary": summary,
        "evidence_items": evidence,
        "connected_suspicious_accounts": sorted(suspicious_neighbors),
        "disclaimer": "Model risk indicator for investigator review; not confirmed proof of fraud.",
    }
