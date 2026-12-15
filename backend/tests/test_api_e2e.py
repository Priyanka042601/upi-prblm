"""End-to-end API, auth, RBAC, graph, tracing, and case management tests."""

import os
from pathlib import Path
import tempfile

from fastapi.testclient import TestClient
import pytest

# Configure isolated test DB & model artifacts before importing app
_TMP_DIR = Path(tempfile.mkdtemp(prefix="muleshield_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DIR / 'test_api.db'}"
os.environ["MODEL_ARTIFACTS_DIR"] = str(_TMP_DIR / "models")
os.environ["DATA_EXPORT_DIR"] = str(_TMP_DIR / "data")
os.environ["JWT_SECRET_KEY"] = "test-only-jwt-secret-key-at-least-32-chars"

from app.config.settings import get_settings  # noqa: E402

get_settings.cache_clear()

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_health_and_auth_rbac(client: TestClient):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    # Unauthenticated request must fail
    assert client.get("/api/dashboard/summary").status_code == 401

    inv_token = _login(client, "investigator@muleshield.in", "Investigate@123")
    admin_token = _login(client, "admin@muleshield.in", "Admin@123")

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {inv_token}"})
    assert me.status_code == 200
    assert me.json()["role"] == "investigator"

    # Investigator cannot start admin-only simulation
    sim_denied = client.post("/api/simulation/step", headers={"Authorization": f"Bearer {inv_token}"})
    assert sim_denied.status_code == 403

    # Admin can step simulation
    sim_ok = client.post("/api/simulation/step", headers={"Authorization": f"Bearer {admin_token}"})
    assert sim_ok.status_code == 200
    assert "transaction_id" in sim_ok.json()


def test_full_investigation_workflow(client: TestClient):
    token = _login(client, "investigator@muleshield.in", "Investigate@123")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Dashboard KPIs & trends
    summary = client.get("/api/dashboard/summary", headers=headers)
    assert summary.status_code == 200
    kpis = summary.json()["kpis"]
    assert kpis["total_accounts_monitored"] > 0
    assert kpis["transactions_analysed"] > 0

    trends = client.get("/api/dashboard/fraud-trends", headers=headers)
    assert trends.status_code == 200
    assert len(trends.json()["series"]) > 0

    # 2. Alerts listing & mark reviewed
    alerts_resp = client.get("/api/fraud/alerts?sort_by=risk_desc", headers=headers)
    assert alerts_resp.status_code == 200
    alerts = alerts_resp.json()["items"]
    assert len(alerts) > 0
    top_alert = alerts[0]

    patch_alert = client.patch(
        f"/api/fraud/alerts/{top_alert['id']}",
        json={"status": "reviewed"},
        headers=headers,
    )
    assert patch_alert.status_code == 200
    assert patch_alert.json()["status"] == "reviewed"

    # 3. Network graph & mule rings
    graph_resp = client.get("/api/graph/network?max_nodes=50", headers=headers)
    assert graph_resp.status_code == 200
    assert graph_resp.json()["node_count"] > 0
    assert graph_resp.json()["edge_count"] > 0

    rings_resp = client.get("/api/graph/mule-rings", headers=headers)
    assert rings_resp.status_code == 200

    # 4. Account investigation & money flow tracing
    target_acc = top_alert["account_id"]
    acc_detail = client.get(f"/api/accounts/{target_acc}", headers=headers)
    assert acc_detail.status_code == 200
    assert "explanation" in acc_detail.json()

    trace_resp = client.get(f"/api/tracing/{target_acc}?max_hops=3", headers=headers)
    assert trace_resp.status_code == 200
    assert "observed_transfers" in trace_resp.json()
    assert "inferred_suspicious_relationships" in trace_resp.json()

    # 5. Create case, add note, update status, verify audit log
    case_resp = client.post(
        "/api/cases",
        json={
            "title": f"Automated E2E Review - {target_acc}",
            "primary_account_id": target_acc,
            "priority": "High",
            "summary": top_alert["explanation_summary"],
        },
        headers=headers,
    )
    assert case_resp.status_code == 201
    case_id = case_resp.json()["id"]

    note_resp = client.post(
        f"/api/cases/{case_id}/notes",
        json={"note_text": "Verified rapid forwarding loop across connected accounts."},
        headers=headers,
    )
    assert note_resp.status_code == 201
    assert len(note_resp.json()["notes"]) == 1

    upd_resp = client.patch(
        f"/api/cases/{case_id}",
        json={"status": "Escalated"},
        headers=headers,
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["status"] == "Escalated"

    audit_resp = client.get("/api/audit-logs", headers=headers)
    assert audit_resp.status_code == 200
    actions = [x["action"] for x in audit_resp.json()["items"]]
    assert "create_case" in actions
    assert "add_case_note" in actions
