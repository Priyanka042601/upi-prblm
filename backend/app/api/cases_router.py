"""Investigation case management, notes, and audit trail endpoints."""

from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import (
    Account,
    AuditLog,
    InvestigationCase,
    InvestigationNote,
    User,
)
from app.schemas.api_schemas import CaseCreateRequest, CaseNoteRequest, CaseUpdateRequest
from app.services.audit_service import record_audit_log
from app.utils.security import get_current_user

router = APIRouter(tags=["Case Management"])


def _serialize_case(case: InvestigationCase, users_map: dict[int, str]) -> dict:
    return {
        "id": case.id,
        "case_number": case.case_number,
        "title": case.title,
        "primary_account_id": case.primary_account_id,
        "ring_id": case.ring_id,
        "status": case.status,
        "priority": case.priority,
        "assigned_investigator_id": case.assigned_investigator_id,
        "assigned_investigator_name": (
            users_map.get(case.assigned_investigator_id) if case.assigned_investigator_id else None
        ),
        "related_accounts": case.related_accounts or [],
        "related_transactions": case.related_transactions or [],
        "summary": case.summary,
        "created_at": case.created_at.isoformat(),
        "updated_at": case.updated_at.isoformat(),
        "notes": [
            {
                "id": n.id,
                "author_name": n.author_name,
                "note_text": n.note_text,
                "created_at": n.created_at.isoformat(),
            }
            for n in sorted(case.notes, key=lambda x: x.created_at, reverse=True)
        ],
    }


@router.get("/api/cases/users/investigators")
def list_investigators(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    users = db.query(User).filter(User.is_active.is_(True)).all()
    return {
        "items": [
            {"id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role}
            for u in users
        ]
    }


@router.post("/api/cases", status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    acc = db.query(Account).filter(Account.account_id == payload.primary_account_id).first()
    if acc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Primary account not found.")

    case_num = f"CASE-2026-{uuid.uuid4().hex[:5].upper()}"
    related_accs = list(dict.fromkeys([payload.primary_account_id] + payload.related_accounts))
    assignee_id = payload.assigned_investigator_id or current_user.id

    case = InvestigationCase(
        case_number=case_num,
        title=payload.title.strip(),
        primary_account_id=payload.primary_account_id,
        ring_id=payload.ring_id,
        status="Open",
        priority=payload.priority,
        assigned_investigator_id=assignee_id,
        created_by_user_id=current_user.id,
        related_accounts=related_accs,
        related_transactions=payload.related_transactions,
        summary=payload.summary,
    )
    db.add(case)
    db.flush()

    record_audit_log(
        db,
        current_user,
        "create_case",
        "investigation_case",
        case.case_number,
        {"primary_account_id": case.primary_account_id, "priority": case.priority},
    )
    db.commit()
    db.refresh(case)
    users_map = {u.id: u.full_name for u in db.query(User).all()}
    return _serialize_case(case, users_map)


@router.get("/api/cases")
def list_cases(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(InvestigationCase)
    if status_filter:
        q = q.filter(InvestigationCase.status == status_filter)
    cases = q.order_by(desc(InvestigationCase.updated_at)).all()
    users_map = {u.id: u.full_name for u in db.query(User).all()}
    return {
        "total": len(cases),
        "items": [_serialize_case(c, users_map) for c in cases],
    }


@router.get("/api/cases/{case_id}")
def get_case(
    case_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    case = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    users_map = {u.id: u.full_name for u in db.query(User).all()}
    return _serialize_case(case, users_map)


@router.patch("/api/cases/{case_id}")
def update_case(
    case_id: int,
    payload: CaseUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")

    changes = {}
    if payload.status is not None:
        case.status = payload.status
        changes["status"] = payload.status
    if payload.priority is not None:
        case.priority = payload.priority
        changes["priority"] = payload.priority
    if payload.assigned_investigator_id is not None:
        assignee = db.query(User).filter(User.id == payload.assigned_investigator_id).first()
        if assignee is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigator not found.")
        case.assigned_investigator_id = assignee.id
        changes["assigned_investigator_id"] = assignee.id
    if payload.summary is not None:
        case.summary = payload.summary
        changes["summary_updated"] = True

    record_audit_log(db, current_user, "update_case", "investigation_case", case.case_number, changes)
    db.commit()
    db.refresh(case)
    users_map = {u.id: u.full_name for u in db.query(User).all()}
    return _serialize_case(case, users_map)


@router.post("/api/cases/{case_id}/notes", status_code=status.HTTP_201_CREATED)
def add_case_note(
    case_id: int,
    payload: CaseNoteRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")

    note = InvestigationNote(
        case_id=case.id,
        author_id=current_user.id,
        author_name=current_user.full_name,
        note_text=payload.note_text.strip(),
    )
    db.add(note)
    record_audit_log(
        db,
        current_user,
        "add_case_note",
        "investigation_case",
        case.case_number,
        {"note_preview": payload.note_text[:80]},
    )
    db.commit()
    db.refresh(case)
    users_map = {u.id: u.full_name for u in db.query(User).all()}
    return _serialize_case(case, users_map)


@router.get("/api/audit-logs")
def list_audit_logs(
    limit: int = Query(default=60, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    logs = db.query(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit).all()
    return {
        "items": [
            {
                "id": l.id,
                "actor_email": l.actor_email,
                "action": l.action,
                "entity_type": l.entity_type,
                "entity_id": l.entity_id,
                "details": l.details,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ]
    }
