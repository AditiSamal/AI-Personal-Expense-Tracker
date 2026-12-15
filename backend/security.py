"""
security.py — auth and privacy layer.

Three responsibilities:
1. Password hashing (never store plaintext passwords)
2. JWT session tokens (stateless auth)
3. Field-level encryption for sensitive data at rest (transaction amounts
   and descriptions are encrypted in the database, not just protected by
   access control — this is the "privacy-aware" requirement from the
   original problem statement)
"""

import os
import datetime
import jwt
from cryptography.fernet import Fernet
from werkzeug.security import generate_password_hash, check_password_hash

JWT_SECRET = os.environ.get("EXPENSE_AI_JWT_SECRET", "dev-secret-change-in-production")
JWT_ALGO = "HS256"
JWT_EXP_HOURS = 24

_KEY_FILE = os.path.join(os.path.dirname(__file__), "encryption.key")


def _load_or_create_encryption_key():
    """
    Generates a Fernet (AES-128-CBC + HMAC) key on first run and reuses it
    on every subsequent run, so previously-encrypted data stays readable.
    In a real deployment this key belongs in a secrets manager, not on disk
    next to the code — noted in the README.
    """
    if os.path.exists(_KEY_FILE):
        with open(_KEY_FILE, "rb") as f:
            return f.read()
    key = Fernet.generate_key()
    with open(_KEY_FILE, "wb") as f:
        f.write(key)
    return key


_fernet = Fernet(_load_or_create_encryption_key())


# --- Password hashing ---------------------------------------------------

def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return check_password_hash(password_hash, password)


# --- Field-level encryption ----------------------------------------------

def encrypt_field(value) -> str:
    """Encrypts any value (converted to string first) for DB storage."""
    if value is None:
        return None
    return _fernet.encrypt(str(value).encode()).decode()


def decrypt_field(token: str) -> str:
    """Decrypts a value previously stored with encrypt_field()."""
    if token is None:
        return None
    return _fernet.decrypt(token.encode()).decode()


# --- JWT session tokens ----------------------------------------------------

def generate_token(user_id: int) -> str:
    payload = {
        "user_id": user_id,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=JWT_EXP_HOURS)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)


def decode_token(token: str):
    """Returns the user_id if valid, or None if invalid/expired."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
        return payload["user_id"]
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None
