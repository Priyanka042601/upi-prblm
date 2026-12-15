"""Dashboard metrics, fraud trends, and ML evaluation report endpoints."""

from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import get_db
from app.models.entities import (
    Account,
    AuditLog,
    FraudAlert,
    FraudPrediction,
    InvestigationCase,
    MuleRing,
    Transaction,
    User,
)
from app.services.fraud_service import get_inference_service
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    settings = get_settings()
    total_accounts = db.query(func.count(Account.id)).scalar() or 0
    total_transactions = db.query(func.count(Transaction.id)).scalar() or 0
    suspicious_accounts = (
        db.query(func.count(FraudPrediction.id))
        .filter(FraudPrediction.risk_probability >= settings.default_risk_threshold)
        .scalar()
        or 0
    )
    active_mule_rings = db.query(func.count(MuleRing.id)).scalar() or 0
    open_investigations = (
        db.query(func.count(InvestigationCase.id))
        .filter(InvestigationCase.status != "Closed")
        .scalar()
        or 0
    )
    high_risk_alerts = (
        db.query(func.count(FraudAlert.id))
        .filter(FraudAlert.risk_category.in_(["High", "Critical"]), FraudAlert.status != "dismissed")
        .scalar()
        or 0
    )

    # Risk distribution across predictions
    dist_rows = (
        db.query(FraudPrediction.classification, func.count(FraudPrediction.id))
        .group_by(FraudPrediction.classification)
        .all()
    )
    risk_distribution = {"Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    for cat, cnt in dist_rows:
        risk_distribution[cat] = int(cnt)

    # Recent alerts
    recent_alerts_q = db.query(FraudAlert).order_by(FraudAlert.risk_score.desc(), FraudAlert.detected_at.desc()).limit(6).all()
    recent_alerts = [
        {
            "id": a.id,
            "alert_code": a.alert_code,
            "account_id": a.account_id,
            "risk_score": a.risk_score,
            "risk_category": a.risk_category,
            "connected_suspicious_count": a.connected_suspicious_count,
            "explanation_summary": a.explanation_summary,
            "status": a.status,
            "detected_at": a.detected_at.isoformat(),
        }
        for a in recent_alerts_q
    ]

    # Recent investigation activity (cases + audit)
    recent_cases = db.query(InvestigationCase).order_by(InvestigationCase.updated_at.desc()).limit(5).all()
    recent_logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(6).all()

    return {
        "kpis": {
            "total_accounts_monitored": int(total_accounts),
            "transactions_analysed": int(total_transactions),
            "suspicious_accounts_detected": int(suspicious_accounts),
            "active_mule_networks": int(active_mule_rings),
            "open_investigations": int(open_investigations),
            "high_risk_alerts": int(high_risk_alerts),
        },
        "risk_distribution": risk_distribution,
        "recent_alerts": recent_alerts,
        "recent_investigations": [
            {
                "id": c.id,
                "case_number": c.case_number,
                "title": c.title,
                "primary_account_id": c.primary_account_id,
                "status": c.status,
                "priority": c.priority,
                "updated_at": c.updated_at.isoformat(),
            }
            for c in recent_cases
        ],
        "recent_activity": [
            {
                "action": log.action,
                "actor_email": log.actor_email,
                "entity_type": log.entity_type,
                "entity_id": log.entity_id,
                "created_at": log.created_at.isoformat(),
            }
            for log in recent_logs
        ],
        "data_notice": "Synthetic UPI-style research simulation dataset.",
    }


@router.get("/fraud-trends")
def get_fraud_trends(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Aggregate daily transaction volume and flagged-account transaction volume."""
    settings = get_settings()
    flagged_ids = {
        row[0]
        for row in db.query(FraudPrediction.account_id)
        .filter(FraudPrediction.risk_probability >= settings.default_risk_threshold)
        .all()
    }
    txs = db.query(Transaction).order_by(Transaction.timestamp.asc()).all()
    daily = defaultdict(lambda: {"total_tx": 0, "flagged_tx": 0, "total_volume": 0.0, "flagged_volume": 0.0})

    for tx in txs:
        day_key = tx.timestamp.strftime("%Y-%m-%d")
        daily[day_key]["total_tx"] += 1
        daily[day_key]["total_volume"] += float(tx.amount)
        if tx.sender_account_id in flagged_ids or tx.receiver_account_id in flagged_ids:
            daily[day_key]["flagged_tx"] += 1
            daily[day_key]["flagged_volume"] += float(tx.amount)

    series = [
        {
            "date": day,
            "total_transactions": vals["total_tx"],
            "flagged_transactions": vals["flagged_tx"],
            "total_volume": round(vals["total_volume"], 2),
            "flagged_volume": round(vals["flagged_volume"], 2),
        }
        for day, vals in sorted(daily.items())
    ]
    return {"series": series}


@router.get("/model-metrics")
def get_model_metrics(_: User = Depends(get_current_user)):
    service = get_inference_service()
    return service.get_evaluation_report()
