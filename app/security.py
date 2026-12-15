"""Hachage PBKDF2 avec sel aléatoire et JWT signé à durée limitée."""
import base64
import hashlib
import hmac
import secrets
import os
from datetime import datetime, timezone, timedelta
import jwt

ITERATIONS = 600_000

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${key.hex()}"

def verify_password(password: str, encoded: str) -> bool:
    try:
        alg, n, salt, expected = encoded.split("$")
        if alg != "pbkdf2_sha256" or int(n) != ITERATIONS:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(n))
        return hmac.compare_digest(actual, bytes.fromhex(expected))
    except (ValueError, TypeError):
        return False

def secret() -> str:
    value = os.getenv("JWT_SECRET", "")
    if len(value) < 32 or value.startswith("REPLACE"):
        raise RuntimeError("JWT_SECRET doit être configuré (générer 32 octets aléatoires).")
    return value

def issue_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "iat": now, "exp": now + timedelta(hours=2), "aud": "cloudguard", "iss": "cloudguard"}, secret(), algorithm="HS256")

def read_token(token: str) -> int:
    payload = jwt.decode(token, secret(), algorithms=["HS256"], audience="cloudguard", issuer="cloudguard", options={"require":["sub","iat","exp","aud","iss"]})
    return int(payload["sub"])
