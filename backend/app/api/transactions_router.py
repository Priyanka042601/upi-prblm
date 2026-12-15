"""Transactions listing, batch simulation, and real-time simulator control."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import get_db
from app.ml.data_generator.upi_simulator import SimulationConfig, SyntheticUPISimulator
from app.models.entities import (
    Account,
    FraudAlert,
    FraudPrediction,
    MuleRing,
    Transaction,
    User,
)
from app.schemas.api_schemas import SimulateBatchRequest, TransactionResponse
from app.services.audit_service import record_audit_log
from app.services.fraud_service import run_fraud_analysis
from app.services.realtime_simulator import realtime_sim
from app.services.ws_manager import ws_hub
from app.utils.security import get_current_user, require_admin

router = APIRouter(tags=["Transactions & Simulation"])


@router.get("/api/transactions")
def list_transactions(
    account_id: Optional[str] = None,
    min_amount: Optional[float] = Query(default=None, ge=0),
    max_amount: Optional[float] = Query(default=None, ge=0),
    limit: int = Query(default=50, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(Transaction)
    if account_id:
        q = q.filter(
            or_(
                Transaction.sender_account_id == account_id,
                Transaction.receiver_account_id == account_id,
            )
        )
    if min_amount is not None:
        q = q.filter(Transaction.amount >= min_amount)
    if max_amount is not None:
        q = q.filter(Transaction.amount <= max_amount)

    total = q.count()
    items = q.order_by(desc(Transaction.timestamp)).offset(offset).limit(limit).all()
    return {
        "total": total,
        "items": [TransactionResponse.model_validate(tx).model_dump() for tx in items],
    }


@router.get("/api/transactions/{transaction_id}", response_model=TransactionResponse)
def get_transaction(
    transaction_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    tx = db.query(Transaction).filter(Transaction.transaction_id == transaction_id).first()
    if tx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found.")
    return TransactionResponse.model_validate(tx)


@router.post("/api/transactions/simulate")
async def simulate_transactions(
    payload: SimulateBatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    if payload.reset_existing:
        db.query(FraudAlert).delete()
        db.query(FraudPrediction).delete()
        db.query(MuleRing).delete()
        db.query(Transaction).delete()
        db.query(Account).delete()
        db.commit()

    cfg = SimulationConfig(
        num_accounts=payload.num_accounts,
        num_transactions=payload.num_transactions,
        mule_percentage=payload.mule_percentage,
        num_fraud_rings=payload.num_fraud_rings,
        avg_amount=payload.avg_amount,
        simulation_days=payload.simulation_days,
        seed=payload.seed,
    )
    sim = SyntheticUPISimulator(cfg)
    acc_df, tx_df = sim.generate()

    settings = get_settings()
    sim.export_to_csv(acc_df, tx_df, settings.data_export_dir)
    added_acc, added_tx = sim.save_to_db(db, acc_df, tx_df)

    record_audit_log(
        db,
        current_user,
        "simulate_dataset",
        "simulation",
        f"seed-{payload.seed}",
        {"accounts_added": added_acc, "transactions_added": added_tx, "reset": payload.reset_existing},
    )
    db.commit()

    analysis = {}
    if payload.run_analysis:
        analysis = run_fraud_analysis(db, actor=current_user)
        await ws_hub.broadcast("dataset_simulated", {"accounts_added": added_acc, "transactions_added": added_tx, **analysis})

    return {
        "accounts_added": added_acc,
        "transactions_added": added_tx,
        "analysis": analysis,
        "disclaimer": "Generated data is 100% synthetic for research evaluation.",
    }


@router.post("/api/simulation/start")
def start_realtime_simulation(
    seed: int = Query(default=101),
    interval_seconds: float = Query(default=3.0, ge=1.0, le=30.0),
    _: User = Depends(require_admin),
):
    return realtime_sim.start(seed=seed, inject_mule_burst=True, interval_seconds=interval_seconds)


@router.post("/api/simulation/stop")
async def stop_realtime_simulation(_: User = Depends(require_admin)):
    return await realtime_sim.stop()


@router.post("/api/simulation/step")
async def step_realtime_simulation(_: User = Depends(require_admin)):
    return await realtime_sim.emit_single_step()


@router.get("/api/simulation/status")
def get_realtime_simulation_status(_: User = Depends(get_current_user)):
    return realtime_sim.status()
