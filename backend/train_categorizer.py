"""
train_categorizer.py — generates a synthetic merchant-description dataset
and trains a TF-IDF + Logistic Regression classifier to auto-categorize
expenses from their description text.

Why this approach (be ready to explain this in an interview):
- Character n-gram TF-IDF handles messy real-world merchant strings
  ("SWIGGY*BLR0234", "UBER   TRIP") without needing a huge vocabulary or
  exact word matches.
- Logistic Regression trains in seconds, gives calibrated probabilities
  (predict_proba) which is what powers the confidence score and the
  "Other" fallback for unrecognized merchants, and is easy to explain to
  a non-ML audience — all real advantages for a hackathon/portfolio
  context, not just "simpler because we ran out of time."

Run standalone:  python3 train_categorizer.py
Produces: category_model.pkl (loaded automatically by ml_categorization.py)
"""

import random
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report

random.seed(42)

# Template phrases per category. In a real product these would come from
# an actual labeled transaction dataset (e.g. from Kaggle) — this
# synthetic set exists so the model works out of the box with zero setup.
TEMPLATES = {
    "Food": [
        "swiggy order", "zomato delivery", "dominos pizza", "mcdonalds meal",
        "starbucks coffee", "kfc order", "cafe coffee day", "dunkin donuts",
        "local restaurant bill", "food court snack", "pizza hut order",
        "subway sandwich", "barbeque nation dinner", "street food vendor"
    ],
    "Transport": [
        "uber ride", "ola cab booking", "irctc train ticket", "petrol pump fuel",
        "metro card recharge", "parking fee", "auto rickshaw fare",
        "diesel refill", "rapido bike ride", "bus ticket booking",
        "toll plaza charge", "cab fare"
    ],
    "Shopping": [
        "amazon purchase", "flipkart order", "myntra clothing", "ajio shopping",
        "electronics store", "decathlon sports gear", "ikea furniture",
        "local mall shopping", "nike shoes purchase", "zara clothing",
        "croma electronics", "reliance digital purchase"
    ],
    "Bills": [
        "electricity bill payment", "water bill payment", "broadband recharge",
        "mobile recharge", "gas cylinder booking", "dth recharge",
        "insurance premium payment", "wifi bill", "credit card bill payment"
    ],
    "Entertainment": [
        "netflix subscription", "bookmyshow tickets", "spotify premium",
        "pvr cinemas ticket", "amazon prime video", "gaming purchase",
        "inox movie ticket", "hotstar subscription", "youtube premium"
    ],
    "Health": [
        "apollo pharmacy", "hospital bill payment", "doctor consultation fee",
        "gym membership fee", "medical store purchase", "health checkup",
        "medplus pharmacy", "dental clinic visit", "diagnostic lab test"
    ],
    "Groceries": [
        "bigbasket order", "local grocery store", "dmart purchase",
        "kirana store bill", "blinkit order", "zepto delivery",
        "grofers order", "vegetable market", "more supermarket"
    ],
    "Rent": [
        "house rent payment", "flat rent transfer", "pg rent payment",
        "landlord rent transfer", "monthly rent nach"
    ],
    "Other": [
        "atm cash withdrawal", "bank service charge", "miscellaneous expense",
        "unknown transaction", "cheque deposit fee", "neft transfer",
        "account maintenance fee"
    ]
}

# Suffixes to add noise/variation, mimicking real transaction strings that
# often carry a location code or reference number.
_SUFFIXES = ["", " mumbai", " delhi", " bangalore", " pune", " chennai",
             " ref001", " txn", " 2607", " ltd"]


def generate_dataset(samples_per_category=70):
    X, y = [], []
    for category, phrases in TEMPLATES.items():
        for _ in range(samples_per_category):
            phrase = random.choice(phrases)
            suffix = random.choice(_SUFFIXES)
            X.append(phrase + suffix)
            y.append(category)
    return X, y


def train_and_save(model_path="category_model.pkl"):
    X, y = generate_dataset()
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))),
        ("clf", LogisticRegression(max_iter=1000))
    ])
    pipeline.fit(X_train, y_train)

    preds = pipeline.predict(X_test)
    accuracy = accuracy_score(y_test, preds)
    print(f"Held-out test accuracy: {accuracy * 100:.1f}%")
    print(classification_report(y_test, preds, zero_division=0))

    joblib.dump(pipeline, model_path)
    print(f"Model saved to {model_path}")
    return accuracy


if __name__ == "__main__":
    train_and_save()
