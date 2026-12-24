"""Encryption for evaluator keys at rest."""
import base64
import hashlib
import hmac

from cryptography.fernet import Fernet

from app.config import settings


def credential_cipher() -> Fernet:
    """Use EVAL_CREDENTIAL_KEY, or derive a separate key from APP_SECRET_KEY when it is blank."""
    config = settings()
    configured = config.eval_credential_key.get_secret_value()
    if configured:
        return Fernet(configured.encode())
    derived = hmac.new(config.app_secret_key.encode(), b'artioq:evaluator-credentials:v1', hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(derived))
