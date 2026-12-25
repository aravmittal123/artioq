"""Encryption for evaluator keys at rest."""
import base64
import hashlib
import hmac

from cryptography.fernet import Fernet

from app.config import settings


def credential_cipher() -> Fernet:
    """Use EVAL_CREDENTIAL_KEY. A value that is not a Fernet key, or a blank one, still yields a safe derived key."""
    config = settings()
    configured = config.eval_credential_key.get_secret_value()
    if configured:
        try:
            return Fernet(configured.encode())
        except ValueError:
            pass
    derived = hmac.new((config.app_secret_key + configured).encode(), b'artioq:evaluator-credentials:v1', hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(derived))
