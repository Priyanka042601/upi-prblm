"""Core fraud scoring orchestration, alert creation, and initial database bootstrap."""

from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional
import uuid

import pandas as pd
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.ml.data_generator.upi_simulator import SimulationConfig, SyntheticUPISimulator
from app.ml.inference.predictor import FraudInferenceService
from app.models.entities import (
    Account,
    FraudAlert,
    FraudPrediction,
    InvestigationCase,
    InvestigationNote,
    MuleRing,
    Transaction,
    User,
)
from app.services.audit_service import record_audit_log
from app.services.fcm_service import dispatch_alert_notifications
from app.utils.security import hash_password


@lru_cache
def get_inference_service() -> FraudInferenceService:
    settings = get_settings()
    return FraudInferenceService(settings.model_artifacts_dir)


def _load_network_dataframes(db: Session) -> tuple[pd.DataFrame, pd.DataFrame]:
    accounts = db.query(Account).all()
    txs = db.query(Transaction).all()

    acc_df = pd.DataFrame(
        [
            {
                "account_id": a.account_id,
                "holder_name": a.holder_name,
                "upi_handle": a.upi_handle,
                "bank_code": a.bank_code,
                "ifsc_code": a.ifsc_code,
                "account_type": a.account_type,
                "balance": a.balance,
                "created_at": a.created_at,
                "ground_truth_is_mule": a.ground_truth_is_mule,
                "ground_truth_scenario": a.ground_truth_scenario,
                "ground_truth_ring_id": a.ground_truth_ring_id,
                "is_synthetic": a.is_synthetic,
            }
            for a in accounts
        ]
    )

    tx_df = pd.DataFrame(
        [
            {
                "transaction_id": t.transaction_id,
                "sender_account_id": t.sender_account_id,
                "receiver_account_id": t.receiver_account_id,
                "amount": t.amount,
                "currency": t.currency,
                "channel": t.channel,
                "timestamp": t.timestamp,
                "reference_note": t.reference_note,
                "ground_truth_is_fraud": t.ground_truth_is_fraud,
                "ground_truth_scenario": t.ground_truth_scenario,
                "is_synthetic": t.is_synthetic,
            }
            for t in txs
        ]
    )
    return acc_df, tx_df


def run_fraud_analysis(
    db: Session,
    risk_threshold: Optional[float] = None,
    actor: Optional[User] = None,
) -> Dict[str, Any]:
    """Score all accounts via offline-trained GraphSAGE, persist predictions, alerts, and mule rings."""
    settings = get_settings()
    threshold = risk_threshold if risk_threshold is not None else settings.default_risk_threshold

    acc_df, tx_df = _load_network_dataframes(db)
    if len(acc_df) == 0:
        return {"accounts_scored": 0, "alerts_created": 0, "mule_rings_detected": 0}

    service = get_inference_service()
    predictions, rings = service.score_network(acc_df, tx_df, risk_threshold=threshold)

    now = datetime.now(timezone.utc)
    # Keep latest prediction cleanly
    db.query(FraudPrediction).delete()
    db.flush()

    pred_by_acc: Dict[str, FraudPrediction] = {}
    for item in predictions:
        pred = FraudPrediction(
            account_id=item["account_id"],
            model_version=item["model_version"],
            model_type=item["model_type"],
            prediction_timestamp=now,
            risk_probability=item["risk_probability"],
            risk_score=item["risk_score"],
            classification=item["classification"],
            supporting_evidence=item["supporting_evidence"],
            feature_snapshot=item["feature_snapshot"],
        )
        db.add(pred)
        pred_by_acc[item["account_id"]] = pred
    db.flush()

    # Upsert alerts for accounts meeting threshold
    existing_open_alerts = {
        a.account_id: a
        for a in db.query(FraudAlert).filter(FraudAlert.status.in_(["open", "investigating", "reviewed"])).all()
    }
    alerts_created = 0
    new_alert_payloads: List[Dict[str, Any]] = []

    for item in predictions:
        if item["risk_probability"] < threshold:
            continue
        acc_id = item["account_id"]
        evidence_block = item["supporting_evidence"]
        connected_susp = len(evidence_block.get("connected_suspicious_accounts", []))
        pred_obj = pred_by_acc[acc_id]

        if acc_id in existing_open_alerts:
            alert = existing_open_alerts[acc_id]
            alert.prediction_id = pred_obj.id
            alert.risk_score = item["risk_score"]
            alert.risk_category = item["classification"]
            alert.connected_suspicious_count = connected_susp
            alert.explanation_summary = evidence_block.get("summary", "")
            alert.evidence_items = evidence_block.get("evidence_items", [])
        else:
            code = f"ALT-{uuid.uuid4().hex[:8].upper()}"
            alert = FraudAlert(
                alert_code=code,
                account_id=acc_id,
                prediction_id=pred_obj.id,
                risk_score=item["risk_score"],
                risk_category=item["classification"],
                connected_suspicious_count=connected_susp,
                explanation_summary=evidence_block.get("summary", ""),
                evidence_items=evidence_block.get("evidence_items", []),
                status="open",
                detected_at=now,
            )
            db.add(alert)
            alerts_created += 1
            new_alert_payloads.append(
                {
                    "alert_code": code,
                    "account_id": acc_id,
                    "risk_score": item["risk_score"],
                    "risk_category": item["classification"],
                    "explanation_summary": alert.explanation_summary,
                }
            )
            dispatch_alert_notifications(
                db=db,
                title=f"{item['classification']} Risk Account Flagged ({acc_id})",
                body=f"Score {item['risk_score']}/100 — {alert.explanation_summary[:140]}",
                severity=item["classification"].lower(),
                account_id=acc_id,
                alert_code=code,
            )

    # Replace detected rings with fresh network-level analysis
    db.query(MuleRing).delete()
    for ring in rings:
        db.add(
            MuleRing(
                ring_id=ring["ring_id"],
                account_count=ring["account_count"],
                account_ids=ring["account_ids"],
                transaction_ids=ring["transaction_ids"],
                aggregate_amount=ring["aggregate_amount"],
                average_risk_score=ring["average_risk_score"],
                risk_indicators=ring["risk_indicators"],
                detection_method=ring["detection_method"],
                status=ring["status"],
                detected_at=now,
            )
        )

    record_audit_log(
        db=db,
        actor=actor,
        action="fraud_network_analysis",
        entity_type="network",
        entity_id="full_graph",
        details={
            "accounts_scored": len(predictions),
            "alerts_created": alerts_created,
            "mule_rings_detected": len(rings),
            "threshold": threshold,
        },
    )
    db.commit()

    return {
        "accounts_scored": len(predictions),
        "alerts_created": alerts_created,
        "mule_rings_detected": len(rings),
        "new_alerts": new_alert_payloads,
    }


def bootstrap_demo_environment(db: Session) -> None:
    """Ensure default investigator/admin users and an initial synthetic UPI dataset exist."""
    if db.query(User).count() == 0:
        admin = User(
            email="admin@muleshield.in",
            full_name="Vikram Mehta (Lead Admin)",
            hashed_password=hash_password("Admin@123"),
            role="admin",
        )
        investigator = User(
            email="investigator@muleshield.in",
            full_name="Ananya Rao (Fraud Investigator)",
            hashed_password=hash_password("Investigate@123"),
            role="investigator",
        )
        investigator2 = User(
            email="rohan.k@muleshield.in",
            full_name="Rohan Kulkarni (Senior Analyst)",
            hashed_password=hash_password("Investigate@123"),
            role="investigator",
        )
        db.add_all([admin, investigator, investigator2])
        db.commit()

    if db.query(Account).count() == 0:
        cfg = SimulationConfig(
            num_accounts=280,
            num_transactions=2400,
            mule_percentage=0.11,
            num_fraud_rings=4,
            avg_amount=8500.0,
            simulation_days=21,
            seed=42,
        )
        sim = SyntheticUPISimulator(cfg)
        acc_df, tx_df = sim.generate()
        sim.save_to_db(db, acc_df, tx_df)
        run_fraud_analysis(db)

        # Seed one initial open case on the highest-risk flagged account for demonstration
        top_alert = db.query(FraudAlert).order_by(FraudAlert.risk_score.desc()).first()
        inv_user = db.query(User).filter(User.role == "investigator").first()
        if top_alert and inv_user and db.query(InvestigationCase).count() == 0:
            ring = next(
                (r for r in db.query(MuleRing).all() if top_alert.account_id in (r.account_ids or [])),
                None,
            )
            related_accs = ring.account_ids if ring else [top_alert.account_id]
            case = InvestigationCase(
                case_number="CASE-2026-0001",
                title=f"Rapid Pass-Through Review — {top_alert.account_id}",
                primary_account_id=top_alert.account_id,
                ring_id=ring.ring_id if ring else None,
                status="Under Investigation",
                priority="Critical" if top_alert.risk_score >= 85 else "High",
                assigned_investigator_id=inv_user.id,
                created_by_user_id=inv_user.id,
                related_accounts=related_accs,
                related_transactions=ring.transaction_ids[:20] if ring else [],
                summary=top_alert.explanation_summary,
            )
            db.add(case)
            db.flush()
            db.add(
                InvestigationNote(
                    case_id=case.id,
                    author_id=inv_user.id,
                    author_name=inv_user.full_name,
                    note_text="Initial GraphSAGE alert triaged. Reviewing multi-hop counterparties and transfer intervals.",
                )
            )
            db.commit()
