"""
test_backend_api.py — automated tests for the Flask backend.
Uses Flask's test client, so no server needs to be running.

Run: python3 test_backend_api.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import database as db

# use a throwaway test database, never the real one
db.DB_PATH = os.path.join(os.path.dirname(__file__), "test_expense_ai.db")
if os.path.exists(db.DB_PATH):
    os.remove(db.DB_PATH)

from app import app  # noqa: E402  (import after DB_PATH override)

client = app.test_client()


def _signup(email="user@test.com", password="test123", name="Test User"):
    r = client.post("/api/signup", json={"name": name, "email": email, "password": password})
    return r.get_json()["token"]


def test_signup_and_login():
    token = _signup("signup_test@test.com")
    assert token
    r = client.post("/api/login", json={"email": "signup_test@test.com", "password": "test123"})
    assert r.status_code == 200
    print("test_signup_and_login: PASS")


def test_duplicate_signup_rejected():
    _signup("dup@test.com")
    r = client.post("/api/signup", json={"name": "X", "email": "dup@test.com", "password": "test123"})
    assert r.status_code == 409
    print("test_duplicate_signup_rejected: PASS")


def test_wrong_password_rejected():
    _signup("wrongpw@test.com")
    r = client.post("/api/login", json={"email": "wrongpw@test.com", "password": "nope"})
    assert r.status_code == 401
    print("test_wrong_password_rejected: PASS")


def test_expense_requires_auth():
    r = client.get("/api/expenses")
    assert r.status_code == 401
    print("test_expense_requires_auth: PASS")


def test_add_and_list_expense_round_trips_correctly():
    token = _signup("expense_test@test.com")
    headers = {"Authorization": f"Bearer {token}"}
    r = client.post("/api/expenses", json={"amount": 500, "description": "Swiggy order", "date": "2026-07-01"}, headers=headers)
    assert r.status_code == 201
    assert r.get_json()["category"] == "Food"

    r2 = client.get("/api/expenses", headers=headers)
    data = r2.get_json()
    assert len(data) == 1
    assert data[0]["amount"] == 500.0  # confirms encryption/decryption round-trips correctly
    assert data[0]["description"] == "Swiggy order"
    print("test_add_and_list_expense_round_trips_correctly: PASS")


def test_users_cannot_see_each_others_data():
    token_a = _signup("isolation_a@test.com")
    token_b = _signup("isolation_b@test.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    client.post("/api/expenses", json={"amount": 999, "description": "private", "date": "2026-07-01"}, headers=headers_a)
    r = client.get("/api/expenses", headers=headers_b)
    assert r.get_json() == [], "PRIVACY BUG: user B can see user A's expenses"
    print("test_users_cannot_see_each_others_data: PASS")


def test_deleted_account_token_stops_working():
    token = _signup("deleteme@test.com")
    headers = {"Authorization": f"Bearer {token}"}
    r = client.delete("/api/account", headers=headers)
    assert r.status_code == 200

    r2 = client.get("/api/expenses", headers=headers)
    assert r2.status_code == 401, "SECURITY BUG: deleted account's token still works"
    print("test_deleted_account_token_stops_working: PASS")


def test_budget_and_overspend_alert():
    token = _signup("budget_test@test.com")
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/budgets", json={"category": "Food", "limit": 1000}, headers=headers)
    client.post("/api/expenses", json={"amount": 1200, "description": "Zomato feast", "date": "2026-07-05"}, headers=headers)

    r = client.get("/api/insights?month=2026-07", headers=headers)
    alerts = r.get_json()["alerts"]
    assert len(alerts) == 1
    assert alerts[0]["severity"] == "exceeded"
    print("test_budget_and_overspend_alert: PASS")


def test_invalid_budget_limit_rejected():
    token = _signup("badbudget@test.com")
    headers = {"Authorization": f"Bearer {token}"}
    r = client.post("/api/budgets", json={"category": "Food", "limit": -50}, headers=headers)
    assert r.status_code == 400
    print("test_invalid_budget_limit_rejected: PASS")


def test_csv_import_skips_broken_rows_without_failing():
    token = _signup("csv_test@test.com")
    headers = {"Authorization": f"Bearer {token}"}
    csv_text = (
        "Date,Description,Amount\n"
        "2026-07-01,Bigbasket order,800\n"
        "not-a-date,broken,abc\n"
        "2026-07-02,Electricity bill,600\n"
    )
    r = client.post("/api/import/csv", json={"csv_text": csv_text}, headers=headers)
    body = r.get_json()
    assert body["imported"] == 2
    assert body["skipped"] == 1
    print("test_csv_import_skips_broken_rows_without_failing: PASS")


def test_health_check():
    r = client.get("/api/health")
    assert r.status_code == 200
    print("test_health_check: PASS")


if __name__ == "__main__":
    tests = [
        test_signup_and_login,
        test_duplicate_signup_rejected,
        test_wrong_password_rejected,
        test_expense_requires_auth,
        test_add_and_list_expense_round_trips_correctly,
        test_users_cannot_see_each_others_data,
        test_deleted_account_token_stops_working,
        test_budget_and_overspend_alert,
        test_invalid_budget_limit_rejected,
        test_csv_import_skips_broken_rows_without_failing,
        test_health_check,
    ]
    for t in tests:
        t()
    print(f"\nALL TESTS PASSED ({len(tests)}/{len(tests)})")

    # clean up the test database
    if os.path.exists(db.DB_PATH):
        os.remove(db.DB_PATH)
