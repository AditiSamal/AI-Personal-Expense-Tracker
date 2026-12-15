"""
seed_demo_data.py — creates a demo account with 3 months of realistic
transaction history, so the dashboard has something meaningful to show
the first time you open it (rather than an empty state).

Run: python3 seed_demo_data.py
Login afterwards with: demo@ledger.app / demo1234
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import random
from app import app
import database as db

random.seed(7)

EMAIL = "demo@ledger.app"
PASSWORD = "demo1234"

EXPENSE_TEMPLATES = [
    ("Food", ["Swiggy dinner order", "Zomato lunch", "Cafe Coffee Day", "Dominos pizza night", "Starbucks coffee"], (150, 700)),
    ("Transport", ["Uber ride to office", "Ola cab airport", "Metro card recharge", "Petrol refill"], (80, 600)),
    ("Groceries", ["Bigbasket order", "DMart purchase", "Local grocery store", "Zepto delivery"], (300, 1800)),
    ("Bills", ["Electricity bill payment", "Mobile recharge", "Broadband bill", "DTH recharge"], (300, 2200)),
    ("Entertainment", ["Netflix subscription", "BookMyShow tickets", "Spotify premium", "PVR movie"], (200, 900)),
    ("Health", ["Apollo Pharmacy", "Gym membership fee", "Doctor consultation"], (200, 1800)),
    ("Shopping", ["Amazon purchase", "Myntra order", "Flipkart electronics"], (400, 3500)),
]

RENT_AMOUNT = 12000


def random_date(year, month):
    day = random.randint(1, 27)
    return f"{year}-{month:02d}-{day:02d}"


def seed():
    with app.app_context() if hasattr(app, "app_context") else _null_ctx():
        pass  # app.py doesn't use Flask-SQLAlchemy context, kept for clarity

    existing = db.get_user_by_email(EMAIL)
    if existing:
        print(f"Demo account already exists ({EMAIL}). Deleting and recreating for a clean run...")
        db.delete_user_and_data(existing["id"])

    from security import hash_password, encrypt_field
    from ml_categorization import categorize

    user_id = db.create_user("Demo User", EMAIL, hash_password(PASSWORD))
    print(f"Created demo user id={user_id}")

    months = [(2026, 5), (2026, 6), (2026, 7)]
    total_created = 0

    for year, month in months:
        # rent, every month, consistent
        db.create_expense(
            user_id, encrypt_field(RENT_AMOUNT), encrypt_field("House rent payment"),
            "Rent", random_date(year, month), "manual"
        )
        total_created += 1

        for category, descriptions, amount_range in EXPENSE_TEMPLATES:
            count = random.randint(3, 6)
            for _ in range(count):
                desc = random.choice(descriptions)
                amount = random.randint(*amount_range)
                # engineer a July food spike so the demo has a visible pattern + alert
                if category == "Food" and month == 7:
                    amount = int(amount * 1.8)
                db.create_expense(
                    user_id, encrypt_field(amount), encrypt_field(desc),
                    category, random_date(year, month), "manual"
                )
                total_created += 1

    # budgets, deliberately tight on Food so the demo shows a real alert
    db.upsert_budget(user_id, "Food", 2500, "monthly")
    db.upsert_budget(user_id, "Transport", 2000, "monthly")
    db.upsert_budget(user_id, "Groceries", 4000, "monthly")
    db.upsert_budget(user_id, "Entertainment", 1500, "monthly")
    db.upsert_budget(user_id, "Rent", 12000, "monthly")

    print(f"Created {total_created} expenses across {len(months)} months.")
    print(f"\nLogin with:\n  email:    {EMAIL}\n  password: {PASSWORD}")


class _null_ctx:
    def __enter__(self): return self
    def __exit__(self, *a): return False


if __name__ == "__main__":
    seed()
