"""Automated API and business-logic tests for FinPulse Expense Tracker."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import init_db
from app.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_expenses.db"
    monkeypatch.setenv("EXPENSE_TRACKER_DB", str(db_file))
    init_db()
    with TestClient(app) as test_client:
        # Clear seeded demo data so unit tests run against a deterministic slate
        with_reset = tmp_path / "empty.db"
        monkeypatch.setenv("EXPENSE_TRACKER_DB", str(with_reset))
        init_db()
        yield test_client


def test_transaction_crud_and_filtering(client: TestClient):
    r1 = client.post(
        "/api/transactions",
        json={
            "title": "Team Lunch",
            "amount": 640.50,
            "tx_type": "expense",
            "category": "Food & Dining",
            "tx_date": "2026-12-02",
            "notes": "UPI payment",
        },
    )
    assert r1.status_code == 201
    tx = r1.json()
    assert tx["amount"] == 640.50

    r2 = client.post(
        "/api/transactions",
        json={
            "title": "Consulting Payout",
            "amount": 15000,
            "tx_type": "income",
            "category": "Freelance",
            "tx_date": "2026-12-03",
        },
    )
    assert r2.status_code == 201

    filtered = client.get("/api/transactions?tx_type=expense&search=lunch").json()
    assert len(filtered) == 1
    assert filtered[0]["title"] == "Team Lunch"

    patched = client.patch(f"/api/transactions/{tx['id']}", json={"amount": 700})
    assert patched.status_code == 200
    assert patched.json()["amount"] == 700.0

    deleted = client.delete(f"/api/transactions/{tx['id']}")
    assert deleted.status_code == 204
    assert client.delete(f"/api/transactions/{tx['id']}").status_code == 404


def test_budgets_and_analytics_insights(client: TestClient):
    client.put("/api/budgets", json={"category": "Food & Dining", "monthly_limit": 1000})
    client.post(
        "/api/transactions",
        json={
            "title": "Salary",
            "amount": 10000,
            "tx_type": "income",
            "category": "Salary",
            "tx_date": "2026-12-01",
        },
    )
    client.post(
        "/api/transactions",
        json={
            "title": "Dinner",
            "amount": 1150,
            "tx_type": "expense",
            "category": "Food & Dining",
            "tx_date": "2026-12-02",
        },
    )

    analytics = client.get("/api/analytics?month=2026-12").json()
    assert analytics["summary"]["income"] == 10000.0
    assert analytics["summary"]["expenses"] == 1150.0
    assert analytics["summary"]["net_savings"] == 8850.0
    assert analytics["budgets"][0]["status"] == "exceeded"
    assert any("exceeded" in item["message"].lower() for item in analytics["insights"])


def test_recurring_rule_processing_and_csv_export(client: TestClient):
    rule = client.post(
        "/api/recurring",
        json={
            "title": "Gym Membership",
            "amount": 1200,
            "tx_type": "expense",
            "category": "Healthcare",
            "frequency": "monthly",
            "next_run_date": "2026-10-01",
        },
    )
    assert rule.status_code == 201
    rule_id = rule.json()["id"]

    # Process up to 2026-12-04 -> should create Oct 1, Nov 1, Dec 1 (3 occurrences)
    processed = client.post("/api/recurring/process?as_of=2026-12-04").json()
    assert processed["processed_count"] == 3

    rules_after = client.get("/api/recurring").json()
    updated_rule = next(r for r in rules_after if r["id"] == rule_id)
    assert updated_rule["next_run_date"] == "2027-01-01"

    paused = client.patch(f"/api/recurring/{rule_id}", json={"active": False})
    assert paused.status_code == 200
    assert paused.json()["active"] is False

    csv_res = client.get("/api/transactions/export")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Gym Membership" in csv_res.text


def test_dashboard_health_and_demo_seed(client: TestClient):
    assert client.get("/api/health").json() == {"status": "ok"}
    home = client.get("/")
    assert home.status_code == 200
    assert "FinPulse" in home.text

    seeded = client.post("/api/demo/reset").json()
    assert seeded["inserted_transactions"] > 0
    assert seeded["inserted_budgets"] > 0
    assert seeded["inserted_recurring"] > 0

