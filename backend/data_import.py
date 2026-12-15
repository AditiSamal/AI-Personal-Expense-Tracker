"""
data_import.py — parses a CSV (e.g. a bank statement export) into expense
records ready for auto-categorization and insertion.

Accepts flexible column naming since real bank exports are inconsistent
(e.g. "Narration" vs "Description", "Debit" vs "Amount").
"""

import csv
import io

_DESCRIPTION_KEYS = ["description", "narration", "particulars", "details"]
_AMOUNT_KEYS = ["amount", "debit", "withdrawal amt", "withdrawal"]
_DATE_KEYS = ["date", "transaction date", "value date"]


def _find_key(normalized_row, candidates):
    for key in candidates:
        if key in normalized_row:
            return normalized_row[key]
    return None


def parse_csv(csv_text: str):
    """
    Returns (rows, total_row_count) where rows is a list of
    {"date": str, "description": str, "amount": float} and total_row_count
    is how many data rows were in the CSV (including ones that got
    skipped) -- callers use this to report an accurate skipped count,
    rather than just "everything that made it through parsed fine."
    """
    reader = csv.DictReader(io.StringIO(csv_text))
    rows = []
    total = 0

    for raw_row in reader:
        total += 1
        normalized = {
            (k or "").strip().lower(): (v or "").strip()
            for k, v in raw_row.items()
        }

        date = _find_key(normalized, _DATE_KEYS)
        description = _find_key(normalized, _DESCRIPTION_KEYS)
        amount_raw = _find_key(normalized, _AMOUNT_KEYS)

        if not date or not description or not amount_raw:
            continue

        try:
            amount = float(amount_raw.replace(",", "").replace("₹", "").strip())
        except ValueError:
            continue

        normalized_date = _normalize_date(date)
        if normalized_date is None:
            continue

        rows.append({
            "date": normalized_date,
            "description": description,
            "amount": amount
        })

    return rows, total


def _normalize_date(date_str):
    """Tries a few common formats; returns YYYY-MM-DD or None if unparseable."""
    import datetime
    formats = ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%d %b %Y"]
    for fmt in formats:
        try:
            return datetime.datetime.strptime(date_str, fmt).date().isoformat()
        except ValueError:
            continue
    return None
