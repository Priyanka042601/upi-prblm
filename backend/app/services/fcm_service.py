"""Firebase Cloud Messaging & database notification dispatch."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.models.entities import Notification, User

logger = logging.getLogger(__name__)
_fcm_initialized = False


def _ensure_fcm_app() -> bool:
    global _fcm_initialized
    settings = get_settings()
    if not settings.fcm_enabled or not settings.fcm_credentials_path:
        return False
    if _fcm_initialized:
        return True
    cred_path = Path(settings.fcm_credentials_path)
    if not cred_path.exists():
        logger.warning("FCM credentials file not found at %s; falling back to in-app queue.", cred_path)
        return False
    try:
        import firebase_admin
        from firebase_admin import credentials

        if not firebase_admin._apps:
            cred = credentials.Certificate(str(cred_path))
            firebase_admin.initialize_app(cred)
        _fcm_initialized = True
        return True
    except Exception as exc:
        logger.warning("Failed to initialize Firebase Admin SDK: %s", exc)
        return False


def dispatch_alert_notifications(
    db: Session,
    title: str,
    body: str,
    severity: str,
    account_id: str,
    alert_code: str,
) -> int:
    """Create persistent notifications for active users and push via FCM when configured."""
    users = db.query(User).filter(User.is_active.is_(True), User.notifications_enabled.is_(True)).all()
    fcm_ready = _ensure_fcm_app()
    created = 0

    for user in users:
        db.add(
            Notification(
                user_id=user.id,
                title=title,
                body=body,
                severity=severity,
                account_id=account_id,
                alert_code=alert_code,
                is_read=False,
            )
        )
        created += 1

        if fcm_ready and user.fcm_token:
            try:
                from firebase_admin import messaging

                msg = messaging.Message(
                    notification=messaging.Notification(title=title, body=body),
                    data={"account_id": account_id, "alert_code": alert_code, "severity": severity},
                    token=user.fcm_token,
                )
                messaging.send(msg)
            except Exception as exc:
                logger.warning("FCM send failed for user %s: %s", user.email, exc)

    return created
