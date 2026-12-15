"""Fraud analysis trigger and alert management endpoints."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import FraudAlert, User
from app.schemas.api_schemas import AlertUpdateRequest
from app.services.audit_service import record_audit_log
from app.services.fraud_service import run_fraud_analysis
from app.services.ws_manager import ws_hub
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/fraud", tags=["Fraud Detection & Alerts"])


def _serialize_alert(alert: FraudAlert, users_map: dict[int, str]) -> dict:
    return {
        "id": alert.id,
        "alert_code": alert.alert_code,
        "account_id": alert.account_id,
        "risk_score": alert.risk_score,
        "risk_category": alert.risk_category,
        "connected_suspicious_count": alert.connected_suspicious_count,
        "explanation_summary": alert.explanation_summary,
        "evidence_items": alert.evidence_items or [],
        "status": alert.status,
        "assigned_to_user_id": alert.assigned_to_user_id,
        "assigned_to_name": users_map.get(alert.assigned_to_user_id) if alert.assigned_to_user_id else None,
        "detected_at": alert.detected_at.isoformat(),
        "reviewed_at": alert.reviewed_at.isoformat() if alert.reviewed_at else None,
    }


@router.post("/analyze")
async def analyze_network(
    risk_threshold: Optional[float] = Query(default=None, ge=0.1, le=0.99),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = run_fraud_analysis(db, risk_threshold=risk_threshold, actor=current_user)
    await ws_hub.broadcast("analysis_completed", result)
    return result


@router.get("/alerts")
def list_alerts(
    risk_category: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    sort_by: str = Query(default="date_desc", pattern="^(date_desc|date_asc|risk_desc|risk_asc)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(FraudAlert)
    if risk_category:
        q = q.filter(FraudAlert.risk_category.ilike(risk_category.strip()))
    if status_filter:
        q = q.filter(FraudAlert.status == status_filter.strip().lower())

    if sort_by == "date_asc":
        q = q.order_by(FraudAlert.detected_at.asc())
    elif sort_by == "risk_desc":
        q = q.order_by(desc(FraudAlert.risk_score), desc(FraudAlert.detected_at))
    elif sort_by == "risk_asc":
        q = q.order_by(FraudAlert.risk_score.asc(), desc(FraudAlert.detected_at))
    else:
        q = q.order_by(desc(FraudAlert.detected_at), desc(FraudAlert.risk_score))

    total = q.count()
    alerts = q.offset(offset).limit(limit).all()
    users_map = {u.id: u.full_name for u in db.query(User).all()}
    return {
        "total": total,
        "items": [_serialize_alert(a, users_map) for a in alerts],
    }


@router.get("/alerts/{alert_id}")
def get_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    alert = db.query(FraudAlert).filter(FraudAlert.id == alert_id).first()
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    users_map = {u.id: u.full_name for u in db.query(User).all()}
    return _serialize_alert(alert, users_map)


@router.patch("/alerts/{alert_id}")
def update_alert(
    alert_id: int,
    payload: AlertUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    alert = db.query(FraudAlert).filter(FraudAlert.id == alert_id).first()
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")

    changes = {}
    if payload.status is not None:
        alert.status = payload.status
        changes["status"] = payload.status
        if payload.status in ("reviewed", "investigating"):
            alert.reviewed_at = datetime.now(timezone.utc)
    if payload.assigned_to_user_id is not None:
        assignee = db.query(User).filter(User.id == payload.assigned_to_user_id).first()
        if assignee is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignee user not found.")
        alert.assigned_to_user_id = assignee.id
        changes["assigned_to_user_id"] = assignee.id

    record_audit_log(db, current_user, "update_alert", "fraud_alert", alert.alert_code, changes)
    db.commit()
    db.refresh(alert)
    users_map = {u.id: u.full_name for u in db.query(User).all()}
    return _serialize_alert(alert, users_map)
