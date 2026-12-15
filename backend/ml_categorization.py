"""
ml_categorization.py — thin wrapper around the trained model.

Loads category_model.pkl once (training it first if it doesn't exist yet),
and exposes a single function other modules call.
"""

import os
import joblib

MODEL_PATH = os.path.join(os.path.dirname(__file__), "category_model.pkl")
CONFIDENCE_THRESHOLD = 0.30  # below this, we don't trust the prediction

_model = None


def _get_model():
    global _model
    if _model is None:
        if not os.path.exists(MODEL_PATH):
            from train_categorizer import train_and_save
            train_and_save(MODEL_PATH)
        _model = joblib.load(MODEL_PATH)
    return _model


def categorize(description: str) -> dict:
    """
    Returns {"category": str, "confidence": float}.
    Falls back to "Other" with a low confidence score for empty input or
    predictions the model isn't confident about, rather than guessing.
    """
    if not description or not description.strip():
        return {"category": "Other", "confidence": 0.0}

    model = _get_model()
    proba = model.predict_proba([description])[0]
    classes = model.classes_
    best_idx = proba.argmax()
    best_category = classes[best_idx]
    best_confidence = float(proba[best_idx])

    if best_confidence < CONFIDENCE_THRESHOLD:
        return {"category": "Other", "confidence": round(best_confidence, 3)}

    return {"category": str(best_category), "confidence": round(best_confidence, 3)}


if __name__ == "__main__":
    # quick manual check on descriptions the model has never seen verbatim
    test_cases = [
        "Swiggy order #4521 Koramangala",
        "UBER *TRIP HELP.UBER.COM",
        "NEFT-HDFC0001234-JOHN DOE-RENT",
        "asdkjaslkdjalksjd",  # gibberish -> should fall back to Other
        "Amazon.in purchase electronics",
        "Apollo Pharmacy bill",
    ]
    for desc in test_cases:
        result = categorize(desc)
        print(f"{desc!r:45s} -> {result}")
