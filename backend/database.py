"""
database.py — schema definition and query helpers, using Python's built-in
sqlite3 module directly (no ORM dependency required to run this project).

Tables:
  users     (id, name, email, password_hash, created_at)
  expenses  (id, user_id, amount_encrypted, description_encrypted,
             category, date, source, created_at)
  budgets   (id, user_id, category, limit_amount, period)

Note on what's encrypted vs. not: amount and description are encrypted at
rest (see security.py) since together they reveal exactly what someone
bought and for how much. category and date are left unencrypted because
the insights engine needs to group and compare by them — encrypting those
too would mean decrypting every row just to run a GROUP BY, for privacy
benefit that's marginal (a category label alone, like "Food", reveals far
less than a merchant name + exact amount does).
"""

import sqlite3
import os
import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "expense_ai.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount_encrypted TEXT NOT NULL,
            description_encrypted TEXT,
            category TEXT NOT NULL,
            date TEXT NOT NULL,
            source TEXT DEFAULT 'manual',
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            limit_amount REAL NOT NULL,
            period TEXT DEFAULT 'monthly',
            UNIQUE(user_id, category),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)
    conn.commit()
    conn.close()


def now_iso():
    return datetime.datetime.utcnow().isoformat()


# --- Users ---

def create_user(name, email, password_hash):
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
        (name, email, password_hash, now_iso())
    )
    conn.commit()
    user_id = cur.lastrowid
    conn.close()
    return user_id


def get_user_by_email(email):
    conn = get_connection()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id):
    conn = get_connection()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def delete_user_and_data(user_id):
    conn = get_connection()
    conn.execute("DELETE FROM expenses WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM budgets WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()


# --- Expenses ---

def create_expense(user_id, amount_encrypted, description_encrypted, category, date, source="manual"):
    conn = get_connection()
    cur = conn.execute(
        """INSERT INTO expenses
           (user_id, amount_encrypted, description_encrypted, category, date, source, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (user_id, amount_encrypted, description_encrypted, category, date, source, now_iso())
    )
    conn.commit()
    expense_id = cur.lastrowid
    conn.close()
    return expense_id


def get_expenses_for_user(user_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM expenses WHERE user_id = ? ORDER BY date DESC, id DESC", (user_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_expense(expense_id, user_id):
    conn = get_connection()
    cur = conn.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (expense_id, user_id))
    conn.commit()
    deleted = cur.rowcount > 0
    conn.close()
    return deleted


# --- Budgets ---

def upsert_budget(user_id, category, limit_amount, period="monthly"):
    conn = get_connection()
    conn.execute(
        """INSERT INTO budgets (user_id, category, limit_amount, period)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(user_id, category) DO UPDATE SET limit_amount = excluded.limit_amount, period = excluded.period""",
        (user_id, category, limit_amount, period)
    )
    conn.commit()
    conn.close()


def get_budgets_for_user(user_id):
    conn = get_connection()
    rows = conn.execute("SELECT * FROM budgets WHERE user_id = ?", (user_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]
