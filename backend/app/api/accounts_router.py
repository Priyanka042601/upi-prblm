"""Accounts exploration, detailed investigation metrics, and connections endpoints."""

from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import get_db
from app.models.entities import Account, FraudAlert, FraudPrediction, Transaction, User
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/accounts", tags=["Accounts"])


@router.get("")
def list_accounts(
    search: Optional[str] = None,
    risk_category: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    preds = {p.account_id: p for p in db.query(FraudPrediction).all()}
    q = db.query(Account)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Account.account_id.ilike(term),
                Account.holder_name.ilike(term),
                Account.upi_handle.ilike(term),
            )
        )
    accounts = q.all()

    enriched = []
    for a in accounts:
        pred = preds.get(a.account_id)
        cat = pred.classification if pred else "Low"
        if risk_category and cat.lower() != risk_category.lower():
            continue
        enriched.append(
            {
                "account_id": a.account_id,
                "holder_name": a.holder_name,
                "upi_handle": a.upi_handle,
                "bank_code": a.bank_code,
                "ifsc_code": a.ifsc_code,
                "account_type": a.account_type,
                "balance": a.balance,
                "risk_score": pred.risk_score if pred else 0,
                "risk_category": cat,
                "risk_probability": pred.risk_probability if pred else 0.0,
                "is_synthetic": a.is_synthetic,
            }
        )

    enriched.sort(key=lambda x: x["risk_score"], reverse=True)
    return {"total": len(enriched), "items": enriched[offset : offset + limit]}


@router.get("/{account_id}")
def get_account_detail(
    account_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    acc = db.query(Account).filter(Account.account_id == account_id).first()
    if acc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    settings = get_settings()
    pred = (
        db.query(FraudPrediction)
        .filter(FraudPrediction.account_id == account_id)
        .order_by(desc(FraudPrediction.prediction_timestamp))
        .first()
    )
    alerts = (
        db.query(FraudAlert)
        .filter(FraudAlert.account_id == account_id)
        .order_by(desc(FraudAlert.detected_at))
        .all()
    )

    txs = (
        db.query(Transaction)
        .filter(or_(Transaction.sender_account_id == account_id, Transaction.receiver_account_id == account_id))
        .order_by(desc(Transaction.timestamp))
        .all()
    )

    in_txs = [t for t in txs if t.receiver_account_id == account_id]
    out_txs = [t for t in txs if t.sender_account_id == account_id]
    total_in = round(sum(t.amount for t in in_txs), 2)
    total_out = round(sum(t.amount for t in out_txs), 2)

    counterparties = {t.sender_account_id for t in in_txs} | {t.receiver_account_id for t in out_txs}
    counterparty_preds: Dict[str, FraudPrediction] = {}
    if counterparties:
        for p in db.query(FraudPrediction).filter(FraudPrediction.account_id.in_(list(counterparties))).all():
            counterparty_preds[p.account_id] = p

    connected_suspicious = sorted(
        [cid for cid, p in counterparty_preds.items() if p.risk_probability >= settings.default_risk_threshold]
    )

    feat = pred.feature_snapshot if pred else {}
    avg_delay_sec = feat.get("avg_forwarding_delay_sec")
    avg_fwd_mins = round(avg_delay_sec / 60.0, 2) if avg_delay_sec is not None and avg_delay_sec < 86400 * 2 else None

    return {
        "account_id": acc.account_id,
        "holder_name": acc.holder_name,
        "upi_handle": acc.upi_handle,
        "bank_code": acc.bank_code,
        "ifsc_code": acc.ifsc_code,
        "account_type": acc.account_type,
        "balance": acc.balance,
        "risk_score": pred.risk_score if pred else 0,
        "risk_category": pred.classification if pred else "Low",
        "risk_probability": pred.risk_probability if pred else 0.0,
        "model_version": pred.model_version if pred else "unscored",
        "is_synthetic": acc.is_synthetic,
        "total_incoming_amount": total_in,
        "total_outgoing_amount": total_out,
        "incoming_tx_count": len(in_txs),
        "outgoing_tx_count": len(out_txs),
        "tx_frequency_per_day": round(float(feat.get("tx_frequency_per_day", 0.0)), 2),
        "avg_forwarding_time_minutes": avg_fwd_mins,
        "connected_accounts_count": len(counterparties),
        "connected_suspicious_accounts": connected_suspicious,
        "explanation": pred.supporting_evidence if pred else {"summary": "Not yet scored.", "evidence_items": []},
        "related_alerts": [
            {
                "id": a.id,
                "alert_code": a.alert_code,
                "risk_score": a.risk_score,
                "risk_category": a.risk_category,
                "status": a.status,
                "detected_at": a.detected_at.isoformat(),
                "explanation_summary": a.explanation_summary,
            }
            for a in alerts
        ],
    }


@router.get("/{account_id}/transactions")
def get_account_transactions(
    account_id: str,
    direction: Optional[str] = Query(default=None, pattern="^(incoming|outgoing)$"),
    limit: int = Query(default=80, ge=1, le=300),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(Transaction)
    if direction == "incoming":
        q = q.filter(Transaction.receiver_account_id == account_id)
    elif direction == "outgoing":
        q = q.filter(Transaction.sender_account_id == account_id)
    else:
        q = q.filter(or_(Transaction.sender_account_id == account_id, Transaction.receiver_account_id == account_id))

    txs = q.order_by(desc(Transaction.timestamp)).limit(limit).all()
    return {
        "account_id": account_id,
        "items": [
            {
                "transaction_id": t.transaction_id,
                "sender_account_id": t.sender_account_id,
                "receiver_account_id": t.receiver_account_id,
                "direction": "incoming" if t.receiver_account_id == account_id else "outgoing",
                "amount": t.amount,
                "currency": t.currency,
                "channel": t.channel,
                "timestamp": t.timestamp.isoformat(),
                "reference_note": t.reference_note,
            }
            for t in txs
        ],
    }


@router.get("/{account_id}/connections")
def get_account_connections(
    account_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    txs = (
        db.query(Transaction)
        .filter(or_(Transaction.sender_account_id == account_id, Transaction.receiver_account_id == account_id))
        .all()
    )
    agg: Dict[str, dict] = {}
    for t in txs:
        other = t.sender_account_id if t.receiver_account_id == account_id else t.receiver_account_id
        direction = "incoming" if t.receiver_account_id == account_id else "outgoing"
        entry = agg.setdefault(
            other,
            {"account_id": other, "incoming_amount": 0.0, "outgoing_amount": 0.0, "tx_count": 0},
        )
        entry["tx_count"] += 1
        if direction == "incoming":
            entry["incoming_amount"] += t.amount
        else:
            entry["outgoing_amount"] += t.amount

    if not agg:
        return {"account_id": account_id, "connections": []}

    accs = {a.account_id: a for a in db.query(Account).filter(Account.account_id.in_(list(agg.keys()))).all()}
    preds = {p.account_id: p for p in db.query(FraudPrediction).filter(FraudPrediction.account_id.in_(list(agg.keys()))).all()}

    results = []
    for cid, stats in agg.items():
        acc = accs.get(cid)
        pred = preds.get(cid)
        results.append(
            {
                "account_id": cid,
                "holder_name": acc.holder_name if acc else cid,
                "upi_handle": acc.upi_handle if acc else "",
                "risk_score": pred.risk_score if pred else 0,
                "risk_category": pred.classification if pred else "Low",
                "incoming_amount": round(stats["incoming_amount"], 2),
                "outgoing_amount": round(stats["outgoing_amount"], 2),
                "tx_count": stats["tx_count"],
            }
        )
    results.sort(key=lambda x: (x["risk_score"], x["incoming_amount"] + x["outgoing_amount"]), reverse=True)
    return {"account_id": account_id, "connections": results}
