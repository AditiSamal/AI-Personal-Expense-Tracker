import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

"""
Automated tests for insights_engine.py — plain assert-based, no pytest
required, so anyone on the team can run it with zero setup.

Run: python3 test_insights_engine.py
A clean run prints "ALL TESTS PASSED". Any failure raises an
AssertionError with a clear message pointing at what broke.
"""

from insights_engine import (
    detect_patterns,
    check_overspend_alerts,
    suggest_budgets,
    generate_insights,
    _normalize_category,
)


def test_category_normalization():
    assert _normalize_category("food") == "Food"
    assert _normalize_category("FOOD") == "Food"
    assert _normalize_category("  Food  ") == "Food"
    assert _normalize_category(None) == "Other"
    print("test_category_normalization: PASS")


def test_mismatched_category_casing_still_aggregates_together():
    # simulates messy real-world input: OCR/CSV import returns inconsistent casing
    txns = [
        {"id": "1", "amount": 100, "category": "food", "date": "2026-06-01", "description": "x"},
        {"id": "2", "amount": 200, "category": "Food", "date": "2026-06-05", "description": "x"},
        {"id": "3", "amount": 300, "category": "FOOD", "date": "2026-06-10", "description": "x"},
    ]
    result = generate_insights(txns, [], current_month="2026-06")
    # all 3 should merge into one "Food" bucket totalling 600, not 3 separate categories
    assert result["summary"]["categories_tracked"] == 1, "casing variants were not merged"
    assert result["summary"]["total_spend"] == 600.0
    print("test_mismatched_category_casing_still_aggregates_together: PASS")


def test_empty_transactions_does_not_crash():
    # no current_month passed either -- with zero transactions there's
    # nothing to infer a "latest month" from, so it must resolve to None
    # rather than crashing on an empty list.
    result = generate_insights([], [])
    assert result["patterns"] == []
    assert result["alerts"] == []
    assert result["budget_suggestions"] == []
    assert result["summary"]["month"] is None
    assert result["summary"]["total_spend"] == 0.0
    print("test_empty_transactions_does_not_crash: PASS")


def test_insufficient_history_flag():
    # only one month of data -> patterns should be empty AND flagged why
    txns = [
        {"id": "1", "amount": 500, "category": "Food", "date": "2026-07-01", "description": "x"},
    ]
    result = generate_insights(txns, [], current_month="2026-07")
    assert result["summary"]["insufficient_history"] is True
    assert result["patterns"] == []
    print("test_insufficient_history_flag: PASS")


def test_two_months_clears_insufficient_history_flag():
    txns = [
        {"id": "1", "amount": 500, "category": "Food", "date": "2026-06-01", "description": "x"},
        {"id": "2", "amount": 500, "category": "Food", "date": "2026-07-01", "description": "x"},
    ]
    result = generate_insights(txns, [], current_month="2026-07")
    assert result["summary"]["insufficient_history"] is False
    print("test_two_months_clears_insufficient_history_flag: PASS")


def test_overspend_alert_triggers_at_correct_thresholds():
    txns = [
        {"id": "1", "amount": 950, "category": "Food", "date": "2026-07-01", "description": "x"},
    ]
    budgets = [{"category": "Food", "limit": 1000, "period": "monthly"}]
    alerts = check_overspend_alerts(txns, budgets, current_month="2026-07")
    assert len(alerts) == 1
    assert alerts[0]["severity"] == "warning"  # 95% used -> warning, not exceeded

    txns2 = [
        {"id": "1", "amount": 1200, "category": "Food", "date": "2026-07-01", "description": "x"},
    ]
    alerts2 = check_overspend_alerts(txns2, budgets, current_month="2026-07")
    assert alerts2[0]["severity"] == "exceeded"
    print("test_overspend_alert_triggers_at_correct_thresholds: PASS")


def test_no_alert_when_under_warning_threshold():
    txns = [
        {"id": "1", "amount": 400, "category": "Food", "date": "2026-07-01", "description": "x"},
    ]
    budgets = [{"category": "Food", "limit": 1000, "period": "monthly"}]
    alerts = check_overspend_alerts(txns, budgets, current_month="2026-07")
    assert alerts == []
    print("test_no_alert_when_under_warning_threshold: PASS")


def test_budget_ignores_zero_limit_without_crashing():
    txns = [
        {"id": "1", "amount": 400, "category": "Food", "date": "2026-07-01", "description": "x"},
    ]
    budgets = [{"category": "Food", "limit": 0, "period": "monthly"}]
    alerts = check_overspend_alerts(txns, budgets, current_month="2026-07")
    assert alerts == []  # must not divide by zero or crash
    print("test_budget_ignores_zero_limit_without_crashing: PASS")


def test_refund_reduces_category_total_correctly():
    # a refund/return is modeled as a negative amount
    txns = [
        {"id": "1", "amount": 1000, "category": "Shopping", "date": "2026-07-01", "description": "purchase"},
        {"id": "2", "amount": -300, "category": "Shopping", "date": "2026-07-05", "description": "refund"},
    ]
    result = generate_insights(txns, [], current_month="2026-07")
    assert result["summary"]["total_spend"] == 700.0
    print("test_refund_reduces_category_total_correctly: PASS")


def test_new_category_this_month_flagged_correctly():
    txns = [
        {"id": "1", "amount": 500, "category": "Food", "date": "2026-06-01", "description": "x"},
        {"id": "2", "amount": 500, "category": "Food", "date": "2026-07-01", "description": "x"},
        {"id": "3", "amount": 2000, "category": "Shopping", "date": "2026-07-10", "description": "x"},
    ]
    patterns = detect_patterns(txns, current_month="2026-07")
    shopping_pattern = next(p for p in patterns if p["category"] == "Shopping")
    assert shopping_pattern["type"] == "new_spending"
    assert shopping_pattern["previous_amount"] == 0.0
    print("test_new_category_this_month_flagged_correctly: PASS")


def test_budget_suggestion_confidence_scales_with_history_length():
    txns_one_month = [
        {"id": "1", "amount": 500, "category": "Food", "date": "2026-07-01", "description": "x"},
    ]
    s1 = suggest_budgets(txns_one_month)
    assert s1[0]["confidence"] == "low"

    txns_three_months = [
        {"id": "1", "amount": 500, "category": "Food", "date": "2026-05-01", "description": "x"},
        {"id": "2", "amount": 500, "category": "Food", "date": "2026-06-01", "description": "x"},
        {"id": "3", "amount": 500, "category": "Food", "date": "2026-07-01", "description": "x"},
    ]
    s3 = suggest_budgets(txns_three_months)
    assert s3[0]["confidence"] == "high"
    print("test_budget_suggestion_confidence_scales_with_history_length: PASS")


def test_small_amount_swings_are_ignored_as_noise():
    # a 300% swing on a trivial amount (Rs. 20 -> Rs. 60) should NOT
    # generate a pattern -- it's noise, not a meaningful insight
    txns = [
        {"id": "1", "amount": 20, "category": "Misc", "date": "2026-06-01", "description": "x"},
        {"id": "2", "amount": 60, "category": "Misc", "date": "2026-07-01", "description": "x"},
    ]
    patterns = detect_patterns(txns, current_month="2026-07")
    assert patterns == [], "trivial-amount swing should be filtered out as noise"
    print("test_small_amount_swings_are_ignored_as_noise: PASS")


if __name__ == "__main__":
    tests = [
        test_category_normalization,
        test_mismatched_category_casing_still_aggregates_together,
        test_empty_transactions_does_not_crash,
        test_insufficient_history_flag,
        test_two_months_clears_insufficient_history_flag,
        test_overspend_alert_triggers_at_correct_thresholds,
        test_no_alert_when_under_warning_threshold,
        test_budget_ignores_zero_limit_without_crashing,
        test_refund_reduces_category_total_correctly,
        test_new_category_this_month_flagged_correctly,
        test_budget_suggestion_confidence_scales_with_history_length,
        test_small_amount_swings_are_ignored_as_noise,
    ]
    for t in tests:
        t()
    print("\nALL TESTS PASSED (%d/%d)" % (len(tests), len(tests)))
