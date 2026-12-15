"""Money flow tracing endpoint distinguishing observed paths vs inferred relationships."""

from collections import deque
from datetime import datetime
from typing import Dict, List, Optional, Set

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import get_db
from app.models.entities import Account, FraudPrediction, MuleRing, Transaction, User
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/tracing", tags=["Money Flow Tracer"])


def _parse_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid datetime: {val}") from exc


@router.get("/{account_id}")
def trace_money_flow(
    account_id: str,
    min_amount: Optional[float] = Query(default=None, ge=0),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    max_hops: int = Query(default=3, ge=1, le=5),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    focal = db.query(Account).filter(Account.account_id == account_id).first()
    if focal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    settings = get_settings()
    start_dt = _parse_dt(start_date)
    end_dt = _parse_dt(end_date)

    tx_q = db.query(Transaction).order_by(Transaction.timestamp.asc())
    if min_amount is not None:
        tx_q = tx_q.filter(Transaction.amount >= min_amount)
    if start_dt is not None:
        tx_q = tx_q.filter(Transaction.timestamp >= start_dt)
    if end_dt is not None:
        tx_q = tx_q.filter(Transaction.timestamp <= end_dt)
    all_txs = tx_q.all()

    preds: Dict[str, FraudPrediction] = {p.account_id: p for p in db.query(FraudPrediction).all()}
    accounts: Dict[str, Account] = {a.account_id: a for a in db.query(Account).all()}

    # Build adjacency for forward (downstream) and backward (upstream) multi-hop BFS
    out_adj: Dict[str, List[Transaction]] = {}
    in_adj: Dict[str, List[Transaction]] = {}
    for t in all_txs:
        out_adj.setdefault(t.sender_account_id, []).append(t)
        in_adj.setdefault(t.receiver_account_id, []).append(t)

    observed_transfers: List[dict] = []
    seen_tx_ids: Set[str] = set()

    # Downstream BFS (where money moved FROM account_id)
    q_out = deque([(account_id, 1)])
    visited_out: Set[str] = {account_id}
    while q_out:
        curr, hop = q_out.popleft()
        if hop > max_hops:
            continue
        for t in out_adj.get(curr, [])[:25]:
            if t.transaction_id not in seen_tx_ids:
                seen_tx_ids.add(t.transaction_id)
                observed_transfers.append(
                    {
                        "transaction_id": t.transaction_id,
                        "source_account": t.sender_account_id,
                        "destination_account": t.receiver_account_id,
                        "amount": t.amount,
                        "timestamp": t.timestamp.isoformat(),
                        "hop_sequence": hop,
                        "flow_direction": "downstream",
                        "relationship_type": "observed_transaction",
                        "source_risk_score": preds[t.sender_account_id].risk_score if t.sender_account_id in preds else 0,
                        "destination_risk_score": preds[t.receiver_account_id].risk_score if t.receiver_account_id in preds else 0,
                        "reference_note": t.reference_note,
                    }
                )
            if t.receiver_account_id not in visited_out and hop < max_hops:
                visited_out.add(t.receiver_account_id)
                q_out.append((t.receiver_account_id, hop + 1))

    # Upstream BFS (where funds originated INTO account_id)
    q_in = deque([(account_id, 1)])
    visited_in: Set[str] = {account_id}
    while q_in:
        curr, hop = q_in.popleft()
        if hop > max_hops:
            continue
        for t in in_adj.get(curr, [])[:25]:
            if t.transaction_id not in seen_tx_ids:
                seen_tx_ids.add(t.transaction_id)
                observed_transfers.append(
                    {
                        "transaction_id": t.transaction_id,
                        "source_account": t.sender_account_id,
                        "destination_account": t.receiver_account_id,
                        "amount": t.amount,
                        "timestamp": t.timestamp.isoformat(),
                        "hop_sequence": -hop,
                        "flow_direction": "upstream",
                        "relationship_type": "observed_transaction",
                        "source_risk_score": preds[t.sender_account_id].risk_score if t.sender_account_id in preds else 0,
                        "destination_risk_score": preds[t.receiver_account_id].risk_score if t.receiver_account_id in preds else 0,
                        "reference_note": t.reference_note,
                    }
                )
            if t.sender_account_id not in visited_in and hop < max_hops:
                visited_in.add(t.sender_account_id)
                q_in.append((t.sender_account_id, hop + 1))

    observed_transfers.sort(key=lambda x: x["timestamp"])

    # Inferred suspicious relationships (distinct from directly observed edges!)
    touched_accounts = visited_out | visited_in
    inferred_relationships: List[dict] = []

    rings = db.query(MuleRing).all()
    for ring in rings:
        if account_id in (ring.account_ids or []):
            for member in ring.account_ids:
                if member == account_id:
                    continue
                pred = preds.get(member)
                acc = accounts.get(member)
                inferred_relationships.append(
                    {
                        "source_account": account_id,
                        "related_account": member,
                        "related_holder_name": acc.holder_name if acc else member,
                        "related_risk_score": pred.risk_score if pred else 0,
                        "relationship_type": "inferred_suspicious_cluster",
                        "ring_id": ring.ring_id,
                        "rationale": (
                            f"Co-member in {ring.ring_id} detected via GraphSAGE + suspicious component clustering."
                        ),
                    }
                )

    for aid in sorted(touched_accounts):
        if aid == account_id:
            continue
        pred = preds.get(aid)
        if pred and pred.risk_probability >= settings.default_risk_threshold:
            if not any(r["related_account"] == aid for r in inferred_relationships):
                acc = accounts.get(aid)
                inferred_relationships.append(
                    {
                        "source_account": account_id,
                        "related_account": aid,
                        "related_holder_name": acc.holder_name if acc else aid,
                        "related_risk_score": pred.risk_score,
                        "relationship_type": "inferred_high_risk_hop",
                        "ring_id": None,
                        "rationale": f"Reachable within {max_hops} transfer hops and scored {pred.risk_score}/100 by GraphSAGE.",
                    }
                )

    return {
        "focal_account_id": account_id,
        "focal_risk_score": preds[account_id].risk_score if account_id in preds else 0,
        "observed_transfer_count": len(observed_transfers),
        "observed_transfers": observed_transfers[:150],
        "inferred_suspicious_relationships": inferred_relationships,
        "legend": {
            "observed_transaction": "Directly recorded synthetic UPI transfer edge between source and destination.",
            "inferred_suspicious_cluster": "Model-inferred suspicious association; requires investigator verification.",
        },
    }
