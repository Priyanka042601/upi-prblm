"""Pydantic request and response schemas for MuleShield AI REST API."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


# --- Auth ---
class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=4, max_length=128)


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    role: str = Field(default="investigator", pattern="^(admin|investigator)$")


class PreferencesUpdateRequest(BaseModel):
    notifications_enabled: Optional[bool] = None
    fcm_token: Optional[str] = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    notifications_enabled: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Transactions & Simulation ---
class SimulateBatchRequest(BaseModel):
    num_accounts: int = Field(default=350, ge=30, le=5000)
    num_transactions: int = Field(default=3000, ge=100, le=50000)
    mule_percentage: float = Field(default=0.11, ge=0.02, le=0.40)
    num_fraud_rings: int = Field(default=4, ge=1, le=20)
    avg_amount: float = Field(default=8500.0, ge=100.0, le=500000.0)
    simulation_days: int = Field(default=21, ge=1, le=90)
    seed: int = Field(default=42, ge=0, le=999999)
    reset_existing: bool = False
    run_analysis: bool = True


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    transaction_id: str
    sender_account_id: str
    receiver_account_id: str
    amount: float
    currency: str
    channel: str
    timestamp: datetime
    reference_note: Optional[str]
    is_synthetic: bool


# --- Accounts ---
class AccountSummaryResponse(BaseModel):
    account_id: str
    holder_name: str
    upi_handle: str
    bank_code: str
    ifsc_code: str
    account_type: str
    balance: float
    risk_score: int = 0
    risk_category: str = "Low"
    risk_probability: float = 0.0
    is_synthetic: bool = True


class AccountDetailResponse(AccountSummaryResponse):
    total_incoming_amount: float
    total_outgoing_amount: float
    incoming_tx_count: int
    outgoing_tx_count: int
    tx_frequency_per_day: float
    avg_forwarding_time_minutes: Optional[float]
    connected_accounts_count: int
    connected_suspicious_accounts: List[str]
    explanation: Dict[str, Any]
    related_alerts: List[Dict[str, Any]]


# --- Alerts ---
class AlertResponse(BaseModel):
    id: int
    alert_code: str
    account_id: str
    risk_score: int
    risk_category: str
    connected_suspicious_count: int
    explanation_summary: str
    evidence_items: List[Dict[str, Any]]
    status: str
    assigned_to_user_id: Optional[int]
    assigned_to_name: Optional[str] = None
    detected_at: datetime
    reviewed_at: Optional[datetime]


class AlertUpdateRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(open|reviewed|investigating|dismissed)$")
    assigned_to_user_id: Optional[int] = None


# --- Cases ---
class CaseCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    primary_account_id: str = Field(..., min_length=3, max_length=64)
    ring_id: Optional[str] = None
    priority: str = Field(default="High", pattern="^(Low|Medium|High|Critical)$")
    assigned_investigator_id: Optional[int] = None
    summary: Optional[str] = None
    related_accounts: List[str] = Field(default_factory=list)
    related_transactions: List[str] = Field(default_factory=list)


class CaseUpdateRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(Open|Under Investigation|Escalated|Closed)$")
    priority: Optional[str] = Field(default=None, pattern="^(Low|Medium|High|Critical)$")
    assigned_investigator_id: Optional[int] = None
    summary: Optional[str] = None


class CaseNoteRequest(BaseModel):
    note_text: str = Field(..., min_length=1, max_length=4000)


class CaseNoteResponse(BaseModel):
    id: int
    author_name: str
    note_text: str
    created_at: datetime


class CaseResponse(BaseModel):
    id: int
    case_number: str
    title: str
    primary_account_id: str
    ring_id: Optional[str]
    status: str
    priority: str
    assigned_investigator_id: Optional[int]
    assigned_investigator_name: Optional[str] = None
    related_accounts: List[str]
    related_transactions: List[str]
    summary: Optional[str]
    created_at: datetime
    updated_at: datetime
    notes: List[CaseNoteResponse] = Field(default_factory=list)
