"""Graph explorer and mule ring endpoints."""

from datetime import datetime
from typing import Dict, Optional, Set

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import get_db
from app.models.entities import Account, FraudPrediction, MuleRing, Transaction, User
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/graph", tags=["Graph Explorer"])


def _parse_iso_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid ISO datetime: {value}") from exc


@router.get("/network")
def get_network_graph(
    min_amount: Optional[float] = Query(default=None, ge=0),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    only_suspicious: bool = False,
    max_nodes: int = Query(default=80, ge=10, le=250),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    settings = get_settings()
    start_dt = _parse_iso_dt(start_date)
    end_dt = _parse_iso_dt(end_date)

    preds = {p.account_id: p for p in db.query(FraudPrediction).all()}
    accounts = {a.account_id: a for a in db.query(Account).all()}
    rings = db.query(MuleRing).all()

    ring_by_acc: Dict[str, str] = {}
    for ring in rings:
        for aid in ring.account_ids or []:
            ring_by_acc[aid] = ring.ring_id

    tx_q = db.query(Transaction)
    if min_amount is not None:
        tx_q = tx_q.filter(Transaction.amount >= min_amount)
    if start_dt is not None:
        tx_q = tx_q.filter(Transaction.timestamp >= start_dt)
    if end_dt is not None:
        tx_q = tx_q.filter(Transaction.timestamp <= end_dt)

    txs = tx_q.all()

    # Select focal nodes prioritized by risk score + ring membership
    ranked_acc_ids = sorted(
        accounts.keys(),
        key=lambda aid: (
            preds[aid].risk_score if aid in preds else 0,
            1 if aid in ring_by_acc else 0,
        ),
        reverse=True,
    )

    if only_suspicious:
        seed_nodes = [
            aid
            for aid in ranked_acc_ids
            if aid in preds and preds[aid].risk_probability >= settings.default_risk_threshold
        ][:max_nodes]
    else:
        # Include top high-risk nodes plus their immediate neighbors up to max_nodes
        seed_nodes = ranked_acc_ids[: max(15, max_nodes // 2)]

    selected_set: Set[str] = set(seed_nodes)
    if not only_suspicious:
        for t in txs:
            if len(selected_set) >= max_nodes:
                break
            if t.sender_account_id in selected_set:
                selected_set.add(t.receiver_account_id)
            elif t.receiver_account_id in selected_set:
                selected_set.add(t.sender_account_id)

    # Aggregate directed edges among selected nodes
    edge_agg: Dict[tuple[str, str], dict] = {}
    for t in txs:
        if t.sender_account_id in selected_set and t.receiver_account_id in selected_set:
            key = (t.sender_account_id, t.receiver_account_id)
            if key not in edge_agg:
                edge_agg[key] = {
                    "source": t.sender_account_id,
                    "target": t.receiver_account_id,
                    "total_amount": 0.0,
                    "tx_count": 0,
                    "latest_timestamp": t.timestamp.isoformat(),
                    "is_suspicious_link": (
                        (preds.get(t.sender_account_id) is not None and preds[t.sender_account_id].risk_probability >= settings.default_risk_threshold)
                        and (preds.get(t.receiver_account_id) is not None and preds[t.receiver_account_id].risk_probability >= settings.default_risk_threshold)
                    ),
                }
            edge_agg[key]["total_amount"] += float(t.amount)
            edge_agg[key]["tx_count"] += 1
            if t.timestamp.isoformat() > edge_agg[key]["latest_timestamp"]:
                edge_agg[key]["latest_timestamp"] = t.timestamp.isoformat()

    nodes = []
    for aid in sorted(selected_set):
        acc = accounts.get(aid)
        if not acc:
            continue
        pred = preds.get(aid)
        prob = pred.risk_probability if pred else 0.0
        nodes.append(
            {
                "account_id": aid,
                "holder_name": acc.holder_name,
                "upi_handle": acc.upi_handle,
                "account_type": acc.account_type,
                "risk_score": pred.risk_score if pred else 0,
                "risk_category": pred.classification if pred else "Low",
                "is_suspicious": prob >= settings.default_risk_threshold,
                "ring_id": ring_by_acc.get(aid),
            }
        )

    edges = [
        {**e, "total_amount": round(e["total_amount"], 2)}
        for e in sorted(edge_agg.values(), key=lambda x: x["total_amount"], reverse=True)
    ]

    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": nodes,
        "edges": edges,
        "mule_rings": [
            {
                "ring_id": r.ring_id,
                "account_count": r.account_count,
                "account_ids": r.account_ids,
                "aggregate_amount": r.aggregate_amount,
                "average_risk_score": r.average_risk_score,
            }
            for r in rings
        ],
    }


@router.get("/accounts/{account_id}")
def get_account_ego_graph(
    account_id: str,
    min_amount: Optional[float] = Query(default=None, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    acc = db.query(Account).filter(Account.account_id == account_id).first()
    if acc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    settings = get_settings()
    tx_q = db.query(Transaction).filter(
        or_(Transaction.sender_account_id == account_id, Transaction.receiver_account_id == account_id)
    )
    if min_amount is not None:
        tx_q = tx_q.filter(Transaction.amount >= min_amount)
    hop1_txs = tx_q.all()

    node_ids: Set[str] = {account_id}
    for t in hop1_txs:
        node_ids.add(t.sender_account_id)
        node_ids.add(t.receiver_account_id)

    # Expand one more hop among suspicious neighbors for ring context
    all_txs = (
        db.query(Transaction)
        .filter(
            Transaction.sender_account_id.in_(list(node_ids)),
            Transaction.receiver_account_id.in_(list(node_ids)),
        )
        .all()
    )

    accounts = {a.account_id: a for a in db.query(Account).filter(Account.account_id.in_(list(node_ids))).all()}
    preds = {p.account_id: p for p in db.query(FraudPrediction).filter(FraudPrediction.account_id.in_(list(node_ids))).all()}

    edge_agg: Dict[tuple[str, str], dict] = {}
    for t in all_txs:
        if min_amount is not None and t.amount < min_amount:
            continue
        key = (t.sender_account_id, t.receiver_account_id)
        if key not in edge_agg:
            edge_agg[key] = {
                "source": t.sender_account_id,
                "target": t.receiver_account_id,
                "total_amount": 0.0,
                "tx_count": 0,
                "latest_timestamp": t.timestamp.isoformat(),
                "is_suspicious_link": (
                    (preds.get(t.sender_account_id) is not None and preds[t.sender_account_id].risk_probability >= settings.default_risk_threshold)
                    and (preds.get(t.receiver_account_id) is not None and preds[t.receiver_account_id].risk_probability >= settings.default_risk_threshold)
                ),
            }
        edge_agg[key]["total_amount"] += float(t.amount)
        edge_agg[key]["tx_count"] += 1

    nodes = []
    for aid in sorted(node_ids):
        a = accounts.get(aid)
        p = preds.get(aid)
        if not a:
            continue
        nodes.append(
            {
                "account_id": aid,
                "holder_name": a.holder_name,
                "upi_handle": a.upi_handle,
                "account_type": a.account_type,
                "risk_score": p.risk_score if p else 0,
                "risk_category": p.classification if p else "Low",
                "is_suspicious": bool(p and p.risk_probability >= settings.default_risk_threshold),
                "is_focal": aid == account_id,
            }
        )

    return {
        "focal_account_id": account_id,
        "nodes": nodes,
        "edges": [{**e, "total_amount": round(e["total_amount"], 2)} for e in edge_agg.values()],
    }


@router.get("/mule-rings")
def list_mule_rings(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    rings = db.query(MuleRing).order_by(MuleRing.average_risk_score.desc()).all()
    return {
        "total": len(rings),
        "items": [
            {
                "id": r.id,
                "ring_id": r.ring_id,
                "account_count": r.account_count,
                "account_ids": r.account_ids,
                "transaction_ids": r.transaction_ids,
                "aggregate_amount": r.aggregate_amount,
                "average_risk_score": r.average_risk_score,
                "risk_indicators": r.risk_indicators,
                "detection_method": r.detection_method,
                "status": r.status,
                "detected_at": r.detected_at.isoformat(),
                "disclaimer": "Suspected network cluster inferred by GraphSAGE + component analysis; not confirmed fraud.",
            }
            for r in rings
        ],
    }
