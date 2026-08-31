import secrets
import hashlib
import hmac
import jwt
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from backend.core.config import Settings, get_settings
from backend.core.time import now


class TokenError(Exception):
    """Raised when token encoding, decoding, or verification fails."""
    pass


settings = get_settings()

def generate_numeric_code(length: int = settings.otp_code_length) -> str:
    """Generates a secure cryptographically random numeric string of given length."""
    return "".join(secrets.choice("0123456789") for _ in range(length))

def hash_secret(raw: str, settings: Settings = settings) -> str:
    """ Generate an HMAC-SHA256 hex digest using the server pepper as key"""
    return hmac.new(settings.auth_pepper.get_secret_value().encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()

def verify_secret(raw: str, hash_value: str, settings: Settings = settings) -> bool:
    """Verify a raw secret against an HMAC hex digest in constant time"""
    expected_hash = hash_secret(raw, settings)
    return hmac.compare_digest(expected_hash, hash_value)

def generate_access_token(payload: dict, settings: Settings = settings) -> str:
    """Encode access token with payload, iat, exp, jti"""
    claims = {
        **payload,
        "iat": now(),
        "exp": now() + timedelta(seconds=settings.access_token_ttl_seconds) ,
        "jti": str(uuid4())
    }
    return jwt.encode(
        payload=claims,
        key=settings.jwt_secret.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )

def decode_access_token(token: str, settings: Settings = settings) -> dict:
    """Decode and validate an access token, returning the payload claims."""
    try:
        return jwt.decode(
            jwt=token,
            key=settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "iat", "jti"]},
        )
    except jwt.ExpiredSignatureError as err:
        raise TokenError("Token has expired") from err
    except jwt.InvalidTokenError as err:
        raise TokenError("Invalid token") from err
    except Exception as err:
        raise TokenError(f"Token verification failed: {err}") from err

def generate_refresh_token(length: int = 32) -> str:
    """Generate a cryptographically secure URL-safe random string for refresh tokens."""
    return secrets.token_urlsafe(length)

