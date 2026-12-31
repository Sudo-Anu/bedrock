from __future__ import annotations

import time

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def make_client() -> TestClient:
    settings = Settings(
        database_path=":memory:",  # type: ignore[arg-type]
        seed_demo_data=False,
        module_timeout_seconds=5,
    )
    return TestClient(create_app(settings))


def wait_for_status(client: TestClient, investigation_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = client.get(f"/api/v1/investigations/{investigation_id}")
        data = res.json()
        if data["status"] in {"completed", "partial", "failed", "cancelled"}:
            return data
        time.sleep(0.05)
    raise AssertionError("Investigation did not finish in time")


def test_health_and_modules():
    with make_client() as client:
        health = client.get("/api/v1/health").json()
        assert health["status"] == "ok"
        modules = client.get("/api/v1/modules").json()["items"]
        names = {m["name"] for m in modules}
        assert {"gravatar", "dns", "public_profile_search", "number_metadata", "image_metadata"} <= names


def test_email_investigation_flow():
    with make_client() as client:
        res = client.post(
            "/api/v1/investigations",
            json={"input_type": "email", "value": "analyst@example.com", "mode": "standard"},
        )
        assert res.status_code == 201
        created = res.json()
        finished = wait_for_status(client, created["id"])
        assert finished["status"] == "completed"
        assert set(finished["selected_modules"]) == {"gravatar", "github_public", "pgp", "email_domain"}

        results = client.get(f"/api/v1/investigations/{created['id']}/results").json()
        assert results["findings"]
        assert results["summary"]["evidence_count"] == len(results["findings"])
        for finding in results["findings"]:
            assert finding["source"]
            assert 0.0 <= finding["confidence"] <= 1.0
            assert "confidence_rationale" in finding["metadata"]

        events = client.get(f"/api/v1/investigations/{created['id']}/events").json()["items"]
        assert any(e["type"] == "completed" for e in events)


def test_quick_mode_selects_low_cost_modules_and_invalid_input_rejected():
    with make_client() as client:
        res = client.post(
            "/api/v1/investigations",
            json={"input_type": "domain", "value": "example.com", "mode": "quick"},
        )
        assert res.status_code == 201
        created = res.json()
        finished = wait_for_status(client, created["id"])
        assert set(finished["selected_modules"]) == {"dns", "mx", "spf", "dmarc"}

        bad = client.post(
            "/api/v1/investigations",
            json={"input_type": "email", "value": "not-an-email", "mode": "standard"},
        )
        assert bad.status_code == 422


def test_cancel_and_refresh():
    with make_client() as client:
        res = client.post(
            "/api/v1/investigations",
            json={"input_type": "email", "value": "analyst@example.com", "mode": "standard"},
        )
        investigation_id = res.json()["id"]
        client.post(f"/api/v1/investigations/{investigation_id}/cancel")
        cancelled = wait_for_status(client, investigation_id)
        assert cancelled["status"] == "cancelled"

        refreshed = client.post(f"/api/v1/investigations/{investigation_id}/refresh", json={})
        assert refreshed.status_code == 200
        finished = wait_for_status(client, investigation_id)
        assert finished["status"] == "completed"
