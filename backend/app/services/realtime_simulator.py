"""Background real-time synthetic UPI transaction stream & live fraud scoring."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
from typing import Optional
import uuid

import numpy as np

from app.config.settings import get_settings
from app.database.session import SessionLocal
from app.models.entities import Account, Transaction
from app.services.fraud_service import run_fraud_analysis
from app.services.ws_manager import ws_hub

logger = logging.getLogger(__name__)


class RealtimeSimulationManager:
    """Controls reproducible background transaction streaming for live demonstrations."""

    def __init__(self):
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._seed = 101
        self._step_count = 0
        self._rng = np.random.default_rng(self._seed)
        self._inject_mule_burst = True

    @property
    def is_running(self) -> bool:
        return self._running

    def status(self) -> dict:
        return {
            "running": self._running,
            "seed": self._seed,
            "transactions_emitted": self._step_count,
            "inject_mule_burst": self._inject_mule_burst,
            "disclaimer": "Synthetic simulation stream; not connected to live UPI payment rails.",
        }

    def start(self, seed: int = 101, inject_mule_burst: bool = True, interval_seconds: float = 3.0) -> dict:
        if self._running:
            return self.status()
        self._seed = seed
        self._inject_mule_burst = inject_mule_burst
        self._rng = np.random.default_rng(seed + self._step_count)
        self._running = True
        self._task = asyncio.create_task(self._loop(interval_seconds))
        return self.status()

    async def stop(self) -> dict:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        return self.status()

    async def emit_single_step(self) -> dict:
        """Emit one synthetic transaction, score network, and broadcast via WebSocket."""
        with SessionLocal() as db:
            accounts = db.query(Account).all()
            if len(accounts) < 2:
                return {"emitted": False, "reason": "Insufficient accounts"}

            mule_accounts = [a for a in accounts if a.ground_truth_is_mule]
            normal_accounts = [a for a in accounts if not a.ground_truth_is_mule]
            now = datetime.now(timezone.utc)

            if self._inject_mule_burst and len(mule_accounts) >= 2 and len(normal_accounts) >= 1 and self._step_count % 2 == 0:
                src = normal_accounts[int(self._rng.integers(0, len(normal_accounts)))]
                mule1 = mule_accounts[int(self._rng.integers(0, len(mule_accounts)))]
                mule2 = mule_accounts[int(self._rng.integers(0, len(mule_accounts)))]
                if mule1.account_id == mule2.account_id and len(mule_accounts) > 1:
                    mule2 = mule_accounts[(mule_accounts.index(mule1) + 1) % len(mule_accounts)]
                amt = float(np.round(self._rng.uniform(14000, 42000), 2))
                tx_in = Transaction(
                    transaction_id=f"SYN-LIVE-{uuid.uuid4().hex[:10].upper()}",
                    sender_account_id=src.account_id,
                    receiver_account_id=mule1.account_id,
                    amount=amt,
                    currency="INR",
                    channel="UPI",
                    timestamp=now,
                    reference_note="Simulated Live Inbound",
                    ground_truth_is_fraud=True,
                    ground_truth_scenario="rapid_forwarding",
                    is_synthetic=True,
                )
                tx_out = Transaction(
                    transaction_id=f"SYN-LIVE-{uuid.uuid4().hex[:10].upper()}",
                    sender_account_id=mule1.account_id,
                    receiver_account_id=mule2.account_id,
                    amount=round(amt * 0.94, 2),
                    currency="INR",
                    channel="UPI",
                    timestamp=now,
                    reference_note="Simulated Live Rapid Forward",
                    ground_truth_is_fraud=True,
                    ground_truth_scenario="rapid_forwarding",
                    is_synthetic=True,
                )
                db.add_all([tx_in, tx_out])
                emitted_tx = tx_out
            else:
                idx_s, idx_r = self._rng.choice(len(accounts), size=2, replace=False)
                src = accounts[int(idx_s)]
                dst = accounts[int(idx_r)]
                amt = float(np.round(self._rng.uniform(250, 9500), 2))
                tx = Transaction(
                    transaction_id=f"SYN-LIVE-{uuid.uuid4().hex[:10].upper()}",
                    sender_account_id=src.account_id,
                    receiver_account_id=dst.account_id,
                    amount=amt,
                    currency="INR",
                    channel="UPI",
                    timestamp=now,
                    reference_note="Simulated Live P2P",
                    ground_truth_is_fraud=False,
                    ground_truth_scenario="normal",
                    is_synthetic=True,
                )
                db.add(tx)
                emitted_tx = tx

            db.commit()
            self._step_count += 1

            analysis = run_fraud_analysis(db)
            payload = {
                "transaction_id": emitted_tx.transaction_id,
                "sender_account_id": emitted_tx.sender_account_id,
                "receiver_account_id": emitted_tx.receiver_account_id,
                "amount": emitted_tx.amount,
                "timestamp": emitted_tx.timestamp.isoformat(),
                "alerts_created": analysis["alerts_created"],
                "new_alerts": analysis.get("new_alerts", []),
                "mule_rings_detected": analysis["mule_rings_detected"],
            }

        await ws_hub.broadcast("simulation_tick", payload)
        if payload["new_alerts"]:
            for alert_item in payload["new_alerts"]:
                await ws_hub.broadcast("fraud_alert", alert_item)
        return payload

    async def _loop(self, interval_seconds: float) -> None:
        settings = get_settings()
        delay = max(1.0, interval_seconds or settings.simulation_interval_seconds)
        while self._running:
            try:
                await self.emit_single_step()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.exception("Realtime simulator step failed: %s", exc)
            await asyncio.sleep(delay)


realtime_sim = RealtimeSimulationManager()
