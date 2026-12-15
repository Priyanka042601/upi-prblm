"""Normalized relational ORM models for MuleShield AI."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="investigator")  # admin | investigator
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    fcm_token: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    holder_name: Mapped[str] = mapped_column(String(120), nullable=False)
    upi_handle: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    bank_code: Mapped[str] = mapped_column(String(16), nullable=False)
    ifsc_code: Mapped[str] = mapped_column(String(20), nullable=False)
    account_type: Mapped[str] = mapped_column(String(32), default="savings", nullable=False)  # savings | merchant | salary
    balance: Mapped[float] = mapped_column(Float, default=25000.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Ground-truth simulation labels (kept strictly separate from model predictions)
    ground_truth_is_mule: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    ground_truth_scenario: Mapped[str] = mapped_column(String(64), default="normal", nullable=False)
    ground_truth_ring_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    sender_account_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("accounts.account_id", ondelete="CASCADE"), index=True, nullable=False
    )
    receiver_account_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("accounts.account_id", ondelete="CASCADE"), index=True, nullable=False
    )
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    channel: Mapped[str] = mapped_column(String(32), default="UPI", nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    reference_note: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Ground-truth simulation label
    ground_truth_is_fraud: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    ground_truth_scenario: Mapped[str] = mapped_column(String(64), default="normal", nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        Index("ix_tx_sender_receiver_ts", "sender_account_id", "receiver_account_id", "timestamp"),
    )


class FraudPrediction(Base):
    __tablename__ = "fraud_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("accounts.account_id", ondelete="CASCADE"), index=True, nullable=False
    )
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    model_type: Mapped[str] = mapped_column(String(32), default="graphsage", nullable=False)
    prediction_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True, nullable=False)
    risk_probability: Mapped[float] = mapped_column(Float, nullable=False)
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False)  # 0..100
    classification: Mapped[str] = mapped_column(String(32), nullable=False)  # normal | low | medium | high | critical
    supporting_evidence: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    feature_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class FraudAlert(Base):
    __tablename__ = "fraud_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    account_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("accounts.account_id", ondelete="CASCADE"), index=True, nullable=False
    )
    prediction_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("fraud_predictions.id", ondelete="SET NULL"), nullable=True
    )
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    risk_category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # Low | Medium | High | Critical
    connected_suspicious_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    explanation_summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_items: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False, index=True)  # open | reviewed | investigating | dismissed
    assigned_to_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True, nullable=False)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class MuleRing(Base):
    __tablename__ = "mule_rings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ring_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    account_count: Mapped[int] = mapped_column(Integer, nullable=False)
    account_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    transaction_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    aggregate_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    average_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    risk_indicators: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    detection_method: Mapped[str] = mapped_column(String(64), default="graphsage+connected_components", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="suspected", nullable=False)  # suspected | under_review | confirmed_simulation
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class InvestigationCase(Base):
    __tablename__ = "investigations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_number: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    primary_account_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("accounts.account_id", ondelete="CASCADE"), index=True, nullable=False
    )
    ring_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="Open", nullable=False, index=True)  # Open | Under Investigation | Escalated | Closed
    priority: Mapped[str] = mapped_column(String(32), default="High", nullable=False)
    assigned_investigator_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    related_accounts: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    related_transactions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    notes: Mapped[list["InvestigationNote"]] = relationship(
        "InvestigationNote", back_populates="case", cascade="all, delete-orphan"
    )


class InvestigationNote(Base):
    __tablename__ = "investigation_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("investigations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    author_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    author_name: Mapped[str] = mapped_column(String(120), nullable=False)
    note_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    case: Mapped["InvestigationCase"] = relationship("InvestigationCase", back_populates="notes")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), default="high", nullable=False)
    account_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    alert_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_email: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True, nullable=False)
