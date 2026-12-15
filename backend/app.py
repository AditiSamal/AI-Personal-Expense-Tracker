"""
app.py — the main backend for the expense & budget management app.

Run:  python3 app.py
Serves the API on http://localhost:5000 and the frontend (static files)
on the same origin, so there's no CORS setup needed for local use.
"""

from flask import Flask, request, jsonify, send_from_directory
from functools import wraps
import os

import database as db
from security import (
    hash_password, verify_password,
    generate_token, decode_token,
    encrypt_field, decrypt_field
)
from ml_categorization import categorize
from insights_engine import generate_insights
from data_import import parse_csv

FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")

db.init_db()


# ---------------------------------------------------------------------------
# Auth decorator
# ---------------------------------------------------------------------------

def require_auth(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"error": "Missing or invalid Authorization header"}), 401
        token = auth_header.split(" ", 1)[1]
        user_id = decode_token(token)
        if user_id is None:
            return jsonify({"error": "Invalid or expired token"}), 401
        # A syntactically valid, unexpired token isn't enough on its own --
        # if the account was deleted after the token was issued, the token
        # would otherwise stay "valid" until its natural expiry. Checking
        # the user still exists closes that gap.
        if db.get_user_by_id(user_id) is None:
            return jsonify({"error": "Account no longer exists"}), 401
        request.user_id = user_id
        return f(*args, **kwargs)
    return wrapper


# ---------------------------------------------------------------------------
# Static frontend
# ---------------------------------------------------------------------------

@app.route("/")
def serve_index():
    return send_from_directory(FRONTEND_DIR, "index.html")


# ---------------------------------------------------------------------------
# Auth endpoints
# ---------------------------------------------------------------------------

@app.route("/api/signup", methods=["POST"])
def signup():
    data = request.get_json(force=True, silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not name or not email or not password:
        return jsonify({"error": "name, email, and password are required"}), 400
    if len(password) < 6:
        return jsonify({"error": "password must be at least 6 characters"}), 400
    if db.get_user_by_email(email):
        return jsonify({"error": "an account with this email already exists"}), 409

    user_id = db.create_user(name, email, hash_password(password))
    token = generate_token(user_id)
    return jsonify({"token": token, "user": {"id": user_id, "name": name, "email": email}}), 201


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(force=True, silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    user = db.get_user_by_email(email)
    if not user or not verify_password(password, user["password_hash"]):
        return jsonify({"error": "invalid email or password"}), 401

    token = generate_token(user["id"])
    return jsonify({
        "token": token,
        "user": {"id": user["id"], "name": user["name"], "email": user["email"]}
    })


@app.route("/api/account", methods=["DELETE"])
@require_auth
def delete_account():
    db.delete_user_and_data(request.user_id)
    return jsonify({"status": "account and all associated data deleted"})


# ---------------------------------------------------------------------------
# Expenses
# ---------------------------------------------------------------------------

def _expense_to_json(row):
    return {
        "id": row["id"],
        "amount": float(decrypt_field(row["amount_encrypted"])),
        "description": decrypt_field(row["description_encrypted"]),
        "category": row["category"],
        "date": row["date"],
        "source": row["source"]
    }


@app.route("/api/expenses", methods=["POST"])
@require_auth
def add_expense():
    data = request.get_json(force=True, silent=True) or {}
    amount = data.get("amount")
    description = (data.get("description") or "").strip()
    date = data.get("date")
    manual_category = (data.get("category") or "").strip()

    if amount is None:
        return jsonify({"error": "amount is required"}), 400
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return jsonify({"error": "amount must be a number"}), 400
    if not date:
        return jsonify({"error": "date is required (YYYY-MM-DD)"}), 400

    if manual_category:
        # User is correcting or pre-setting the category themselves --
        # trust them over the model. In a fuller version this correction
        # would also be logged as future training data for the classifier.
        final_category = manual_category.title()
        confidence = 1.0
    else:
        category_result = categorize(description)
        final_category = category_result["category"]
        confidence = category_result["confidence"]

    expense_id = db.create_expense(
        user_id=request.user_id,
        amount_encrypted=encrypt_field(amount),
        description_encrypted=encrypt_field(description),
        category=final_category,
        date=date,
        source=data.get("source", "manual")
    )

    return jsonify({
        "id": expense_id,
        "amount": amount,
        "description": description,
        "category": final_category,
        "confidence": confidence,
        "date": date,
        "source": data.get("source", "manual")
    }), 201


@app.route("/api/expenses", methods=["GET"])
@require_auth
def list_expenses():
    rows = db.get_expenses_for_user(request.user_id)
    return jsonify([_expense_to_json(r) for r in rows])


@app.route("/api/expenses/<int:expense_id>", methods=["DELETE"])
@require_auth
def remove_expense(expense_id):
    deleted = db.delete_expense(expense_id, request.user_id)
    if not deleted:
        return jsonify({"error": "expense not found"}), 404
    return jsonify({"status": "deleted"})


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------

@app.route("/api/budgets", methods=["POST"])
@require_auth
def set_budget():
    data = request.get_json(force=True, silent=True) or {}
    category = (data.get("category") or "").strip().title()
    limit = data.get("limit")

    if not category or limit is None:
        return jsonify({"error": "category and limit are required"}), 400
    try:
        limit = float(limit)
    except (TypeError, ValueError):
        return jsonify({"error": "limit must be a number"}), 400
    if limit <= 0:
        return jsonify({"error": "limit must be greater than 0"}), 400

    db.upsert_budget(request.user_id, category, limit, data.get("period", "monthly"))
    return jsonify({"status": "saved", "category": category, "limit": limit})


@app.route("/api/budgets", methods=["GET"])
@require_auth
def list_budgets():
    rows = db.get_budgets_for_user(request.user_id)
    return jsonify([
        {"category": r["category"], "limit": r["limit_amount"], "period": r["period"]}
        for r in rows
    ])


# ---------------------------------------------------------------------------
# Insights (patterns, alerts, budget suggestions)
# ---------------------------------------------------------------------------

@app.route("/api/insights", methods=["GET"])
@require_auth
def insights():
    expense_rows = db.get_expenses_for_user(request.user_id)
    budget_rows = db.get_budgets_for_user(request.user_id)

    transactions = [
        {
            "id": str(r["id"]),
            "amount": float(decrypt_field(r["amount_encrypted"])),
            "category": r["category"],
            "date": r["date"],
            "description": decrypt_field(r["description_encrypted"])
        }
        for r in expense_rows
    ]
    budgets = [
        {"category": r["category"], "limit": r["limit_amount"], "period": r["period"]}
        for r in budget_rows
    ]

    current_month = request.args.get("month")
    return jsonify(generate_insights(transactions, budgets, current_month))


# ---------------------------------------------------------------------------
# CSV import
# ---------------------------------------------------------------------------

@app.route("/api/import/csv", methods=["POST"])
@require_auth
def import_csv():
    data = request.get_json(force=True, silent=True) or {}
    csv_text = data.get("csv_text")
    if not csv_text:
        return jsonify({"error": "csv_text is required"}), 400

    parsed_rows, total_rows = parse_csv(csv_text)
    imported = 0
    for row in parsed_rows:
        category_result = categorize(row["description"])
        db.create_expense(
            user_id=request.user_id,
            amount_encrypted=encrypt_field(row["amount"]),
            description_encrypted=encrypt_field(row["description"]),
            category=category_result["category"],
            date=row["date"],
            source="csv_import"
        )
        imported += 1

    return jsonify({"imported": imported, "skipped": total_rows - imported})


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
