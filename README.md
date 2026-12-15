# Ledger — AI-Based Personal Expense & Budget Management System

A full-stack app that auto-categorizes expenses using a trained ML model,
detects spending patterns, warns before you go over budget, and suggests
realistic budgets for next month — with encryption applied to sensitive
financial data at rest.

Originally scoped as a 6-person hackathon problem statement; built solo
here as an end-to-end portfolio project covering every layer: backend API,
database, ML categorization, ML insights engine, security, a working
frontend, and an automated test suite (23 tests, all passing).

## What it actually does

1. **Auto-categorization** — type "Swiggy dinner order" into the amount
   field and it's automatically tagged "Food" by a trained classifier, with
   a confidence score. You can override the category manually if it's wrong.
2. **Spending pattern detection** — compares this month vs. last month per
   category and flags meaningful swings (≥15% on amounts that matter, not
   noise on trivial amounts).
3. **Overspend alerts** — warns at 90% of a budget limit, alerts at 100%+.
4. **Personalized budget suggestions** — recommends next month's limit per
   category from a 3-month rolling average, with a confidence label based
   on how much history backs it.
5. **CSV bank statement import** — paste CSV rows, get them auto-categorized
   and imported in bulk, with malformed rows skipped (not failing the batch).
6. **Privacy by design** — transaction amounts and descriptions are
   encrypted at rest (not just access-controlled), passwords are hashed
   (never stored plaintext), and account deletion actually removes all
   associated data, verified by a test, not just claimed.

## Architecture

```
Browser (vanilla JS, no build step)
        │  fetch() calls
        ▼
Flask backend (single process, port 5000)
        │
        ├── security.py         auth (JWT), password hashing, field encryption
        ├── database.py         SQLite via stdlib sqlite3, no ORM dependency
        ├── ml_categorization.py → trained TF-IDF + Logistic Regression model
        ├── insights_engine.py  → patterns, alerts, budget suggestions (rule-based)
        └── data_import.py      → CSV bank statement parser
```

**Design choice worth explaining in an interview:** the original hackathon
plan split this into separate microservices per team member (categorization
on one port, insights on another). Here it's consolidated into one Flask
process because a single person can reasonably own the whole stack, and a
portfolio project should run with one command, not four terminal windows.
The modules themselves are still cleanly separated and independently
testable — `insights_engine.py` and `ml_categorization.py` have zero
dependency on Flask and can be imported and unit-tested standalone (see
`tests/`), so splitting them back into microservices later is a
re-packaging exercise, not a rewrite.

## Setup and run

```bash
cd backend
pip install -r requirements.txt

python3 train_categorizer.py    # trains the classifier (~5 seconds)
python3 seed_demo_data.py       # creates a demo account with 3 months of data
python3 app.py                  # starts the app on http://localhost:5000
```

Open `http://localhost:5000` and log in with:
```
email:    demo@ledger.app
password: demo1234
```

Or sign up with your own account — it starts empty and builds up insights
as you add expenses (patterns need 2 months of data to appear).

## Running the tests

```bash
cd tests
python3 test_backend_api.py       # 11 tests: auth, isolation, budgets, CSV import
python3 test_insights_engine.py   # 12 tests: patterns, alerts, edge cases
```

Both suites use Flask's test client / plain function calls — no server
needs to be running, and no network access is required.

## The ML: what's real and what's a fair caveat

The categorizer is a genuine trained model (TF-IDF character n-grams +
Logistic Regression, `scikit-learn`), not a lookup table — run
`python3 ml_categorization.py` from `backend/` to see it classify
descriptions it's never seen verbatim (e.g. `"Swiggy order #4521 Koramangala"`
→ Food, 44.6% confidence; a garbled string correctly falls back to "Other"
rather than guessing confidently wrong).

**Honest caveat:** training data is synthetic (template phrases + city-name
variations), not real transaction data, so the reported 100% test accuracy
is inflated — it reflects how separable the synthetic templates are, not
real-world performance. This is worth saying proactively in an interview
rather than waiting to be asked; it shows you understand the difference
between a benchmark number and a claim about the real world.

The insights engine (patterns/alerts/suggestions) is deliberately
rule-based statistics, not a trained model — and that's a considered
choice, not a shortcut:
- **Explainable** — every alert traces to a specific, statable rule
- **Works from day one** — no cold-start problem, no training data needed
- **This is what real fintech apps do** — Mint and YNAB use exactly this
  approach for this exact feature
- **Honest extension point** — swap the flat rolling average for a proper
  time-series forecast (e.g. Holt-Winters) as a natural "next step" answer

## Security notes

- Passwords hashed with `werkzeug.security` (PBKDF2), never stored plaintext
- Sessions are JWTs; a deleted account's token is checked against the live
  user table on every request, not just trusted until natural expiry
  (this was a real bug caught during testing — see `test_deleted_account_token_stops_working`)
- Transaction amount and description are encrypted at rest with Fernet
  (AES-128-CBC + HMAC); category and date are left unencrypted since the
  insights engine needs to group by them, and a category label alone
  ("Food") reveals far less than a merchant name + exact amount together
- Cross-user data isolation is enforced on every query (verified by
  `test_users_cannot_see_each_others_data`, which tries to read and delete
  another user's data by guessing IDs)
- `encryption.key` is generated on first run and stored next to the code —
  fine for a local demo, but in a real deployment this belongs in a
  secrets manager, not on disk. Worth saying this out loud, not leaving it
  implicit — it's the kind of gap an interviewer will probe for.

## What's genuinely not built (say this plainly, don't oversell)

- No receipt OCR / SMS parsing (the CSV import covers the "bulk import"
  use case; OCR was scoped as optional in the original plan)
- No password reset flow, no email verification
- No production deployment config (this runs as Flask's dev server, which
  the console output will remind you of every time — that's correct
  behavior, not a bug)
- Frontend has no automated tests (backend and ML logic do)

## File guide

| Path | What it is |
|---|---|
| `backend/app.py` | All API routes |
| `backend/database.py` | SQLite schema and queries |
| `backend/security.py` | Auth, hashing, encryption |
| `backend/ml_categorization.py` + `train_categorizer.py` | The classifier |
| `backend/insights_engine.py` | Patterns, alerts, budget suggestions |
| `backend/data_import.py` | CSV parser |
| `backend/seed_demo_data.py` | Populates a realistic demo account |
| `frontend/` | Vanilla HTML/CSS/JS, no build step, served by Flask |
| `tests/` | 23 automated tests across both suites |
