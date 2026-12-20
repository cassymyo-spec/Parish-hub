import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings


def _legacy():
    digest = hashlib.sha256(("parish-hub-email:" + settings.SECRET_KEY).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _fernet():
    """New keys first (used to encrypt); the old SECRET_KEY-derived key stays last so existing data still decrypts."""
    keys = [Fernet(k.encode()) for k in getattr(settings, "FIELD_ENCRYPTION_KEYS", [])]
    keys.append(_legacy())
    return MultiFernet(keys)


def encrypt(value):
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token):
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return ""
