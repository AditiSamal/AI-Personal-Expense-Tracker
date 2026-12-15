"""
IH-80: ML Insights & Budgeting Engine
Member 4 module — spending pattern detection, overspend alerts,
and personalized budget suggestions.

Input contract (from Member 2 / Member 3):
    A list of categorized transactions, each a dict:
        {
            "id": str,
            "amount": float,
            "category": str,
            "date": "YYYY-MM-DD",
            "description": str
        }

    A list of budgets, each a dict:
        {
            "category": str,
            "limit": float,       # monthly limit
            "period": "monthly"
        }

Output contract (what Member 1 / Member 2 will consume via GET /insights):
    {
        "patterns": [...],
        "alerts": [...],
        "budget_suggestions": [...],
        "summary": {...}
    }
"""

from datetime import datetime
from collections import defaultdict
import statistics


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _month_key(date_str):
    """'2026-07-14' -> '2026-07'"""
    return date_str[:7]


def _normalize_category(category):
    """
    'food ', 'FOOD', 'Food' all collapse to 'Food'. Guards against messy
    category strings coming from OCR/CSV import or inconsistent ML output —
    without this, 'Food' and 'food' would silently be tracked as two
    different categories with no error raised anywhere.
    """
    if category is None:
        return "Other"
    return str(category).strip().title()


def _group_by_month_category(transactions):
    """
    Returns: { "2026-07": { "Food": 4200.0, "Transport": 1100.0, ... }, ... }
    """
    grouped = defaultdict(lambda: defaultdict(float))
    for t in transactions:
        m = _month_key(t["date"])
        cat = _normalize_category(t["category"])
        grouped[m][cat] += float(t["amount"])
    return grouped


def _sorted_months(grouped):
    return sorted(grouped.keys())


# ---------------------------------------------------------------------------
# 1. Spending pattern detection
# ---------------------------------------------------------------------------

def detect_patterns(transactions, current_month=None):
    """
    Compares the current month's spend per category against the previous
    month's, and returns human-readable pattern statements.

    A pattern is only reported if the swing is >= 15% AND the amount involved
    is meaningful (>= 100) — avoids noisy "you spent 300% more" on a Rs. 20
    category that doesn't matter.
    """
    grouped = _group_by_month_category(transactions)
    months = _sorted_months(grouped)
    if len(months) < 2:
        return []  # not enough history yet

    current_month = current_month or months[-1]
    if current_month not in months:
        return []
    idx = months.index(current_month)
    if idx == 0:
        return []
    prev_month = months[idx - 1]

    current = grouped[current_month]
    previous = grouped[prev_month]

    patterns = []
    all_categories = set(current.keys()) | set(previous.keys())

    for cat in all_categories:
        cur_amt = current.get(cat, 0.0)
        prev_amt = previous.get(cat, 0.0)

        if prev_amt == 0 and cur_amt == 0:
            continue

        if prev_amt == 0:
            # brand-new category this month
            if cur_amt >= 100:
                patterns.append({
                    "category": cat,
                    "type": "new_spending",
                    "message": f"You started spending on {cat} this month "
                               f"(₹{cur_amt:.0f}), with no spend last month.",
                    "current_amount": round(cur_amt, 2),
                    "previous_amount": 0.0,
                    "change_pct": None
                })
            continue

        change_pct = ((cur_amt - prev_amt) / prev_amt) * 100
        significant_amount = max(cur_amt, prev_amt) >= 100

        if abs(change_pct) >= 15 and significant_amount:
            direction = "more" if change_pct > 0 else "less"
            patterns.append({
                "category": cat,
                "type": "increase" if change_pct > 0 else "decrease",
                "message": f"You spent {abs(change_pct):.0f}% {direction} on "
                           f"{cat} this month vs. last month "
                           f"(₹{cur_amt:.0f} vs ₹{prev_amt:.0f}).",
                "current_amount": round(cur_amt, 2),
                "previous_amount": round(prev_amt, 2),
                "change_pct": round(change_pct, 1)
            })

    # sort by magnitude of change so the most notable pattern shows first
    patterns.sort(key=lambda p: abs(p["change_pct"]) if p["change_pct"] else 999,
                   reverse=True)
    return patterns


# ---------------------------------------------------------------------------
# 2. Overspend alerts
# ---------------------------------------------------------------------------

def check_overspend_alerts(transactions, budgets, current_month=None,
                            warning_threshold=0.9):
    """
    Compares current month spend per category against the user's budget
    limit for that category.

    Returns alerts at two severities:
      - "warning": spend crossed warning_threshold (default 90%) of limit
      - "exceeded": spend crossed 100% of limit
    """
    grouped = _group_by_month_category(transactions)
    months = _sorted_months(grouped)
    if not months:
        return []

    current_month = current_month or months[-1]
    current_spend = grouped.get(current_month, {})

    budget_map = {_normalize_category(b["category"]): float(b["limit"]) for b in budgets}

    alerts = []
    for cat, limit in budget_map.items():
        if limit <= 0:
            continue
        spent = current_spend.get(cat, 0.0)
        pct_used = spent / limit

        if pct_used >= 1.0:
            alerts.append({
                "category": cat,
                "severity": "exceeded",
                "message": f"You've exceeded your {cat} budget: ₹{spent:.0f} "
                           f"spent of ₹{limit:.0f} limit "
                           f"({pct_used * 100:.0f}%).",
                "spent": round(spent, 2),
                "limit": round(limit, 2),
                "pct_used": round(pct_used * 100, 1)
            })
        elif pct_used >= warning_threshold:
            alerts.append({
                "category": cat,
                "severity": "warning",
                "message": f"You're close to your {cat} budget: ₹{spent:.0f} "
                           f"spent of ₹{limit:.0f} limit "
                           f"({pct_used * 100:.0f}%).",
                "spent": round(spent, 2),
                "limit": round(limit, 2),
                "pct_used": round(pct_used * 100, 1)
            })

    alerts.sort(key=lambda a: a["pct_used"], reverse=True)
    return alerts


# ---------------------------------------------------------------------------
# 3. Personalized budget suggestions
# ---------------------------------------------------------------------------

def suggest_budgets(transactions, lookback_months=3, buffer_pct=0.10):
    """
    Suggests a next-month budget per category using a rolling average of the
    last `lookback_months` of actual spend, plus a small buffer so the
    suggestion isn't so tight it guarantees an alert.

    - >= 2 months of history for a category: average of available months.
    - Exactly 1 month of history: use that month + buffer, flagged low-confidence.
    - No history: not included (nothing to suggest from).
    """
    grouped = _group_by_month_category(transactions)
    months = _sorted_months(grouped)
    if not months:
        return []

    recent_months = months[-lookback_months:]

    per_category_history = defaultdict(list)
    for m in recent_months:
        for cat, amt in grouped[m].items():
            per_category_history[cat].append(amt)

    suggestions = []
    for cat, history in per_category_history.items():
        avg = statistics.mean(history)
        suggested = round(avg * (1 + buffer_pct), -1)  # round to nearest 10

        confidence = "high" if len(history) >= 3 else (
            "medium" if len(history) == 2 else "low"
        )

        suggestions.append({
            "category": cat,
            "suggested_limit": float(suggested),
            "based_on_months": len(history),
            "avg_spend": round(avg, 2),
            "confidence": confidence,
            "message": f"Based on your last {len(history)} month(s), we "
                       f"suggest a {cat} budget of ₹{suggested:.0f}/month."
        })

    suggestions.sort(key=lambda s: s["avg_spend"], reverse=True)
    return suggestions


# ---------------------------------------------------------------------------
# 4. Top-level orchestrator — this is what the API endpoint calls
# ---------------------------------------------------------------------------

def generate_insights(transactions, budgets, current_month=None):
    """
    Single entry point. Member 2 wires GET /insights to call this function
    and return its output as JSON.
    """
    patterns = detect_patterns(transactions, current_month)
    alerts = check_overspend_alerts(transactions, budgets, current_month)
    suggestions = suggest_budgets(transactions)

    grouped = _group_by_month_category(transactions)
    months = _sorted_months(grouped)
    latest_month = current_month or (months[-1] if months else None)
    total_this_month = sum(grouped.get(latest_month, {}).values()) if latest_month else 0.0

    return {
        "patterns": patterns,
        "alerts": alerts,
        "budget_suggestions": suggestions,
        "summary": {
            "month": latest_month,
            "total_spend": round(total_this_month, 2),
            "categories_tracked": len(grouped.get(latest_month, {})) if latest_month else 0,
            "num_alerts": len(alerts),
            "num_patterns": len(patterns),
            # Tells the frontend WHY patterns might be empty, instead of it
            # guessing. Show a "keep logging — insights unlock after your
            # 2nd month" message in the UI when this is true.
            "insufficient_history": len(months) < 2
        }
    }


if __name__ == "__main__":
    # quick smoke test — see demo_and_test.py for the full walkthrough
    import json
    sample_txns = [
        {"id": "1", "amount": 3000, "category": "Food", "date": "2026-06-05", "description": "Zomato"},
        {"id": "2", "amount": 4200, "category": "Food", "date": "2026-07-05", "description": "Swiggy"},
        {"id": "3", "amount": 1000, "category": "Transport", "date": "2026-07-10", "description": "Uber"},
    ]
    sample_budgets = [{"category": "Food", "limit": 4000, "period": "monthly"}]
    print(json.dumps(generate_insights(sample_txns, sample_budgets), indent=2))
