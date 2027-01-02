"""Small secrets at rest (2026-12-28): what must be read again, but not by
whoever finds the database or a copy of it.

A con's email address (app/signup/applications.py) is written encrypted (Fernet:
AES and a check that nothing was changed). The key is worked out from this
instance's own secret, which lives in ``auth.json``, not in the database. So
the database alone, a copy of it or a page of it left on the disk says no
address. Whoever has the whole data directory can read them: the site has to,
to send its letters.

Another secret (``auth.json`` gone) opens nothing: ``unseal`` says "".
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app import auth


def _box() -> Fernet:
    key = hmac.new(auth.instance_secret(), b"vault:v1", hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def seal(text: str) -> str:
    return _box().encrypt(text.encode()).decode("ascii") if text else ""


def unseal(sealed: Any) -> str:
    if not sealed:
        return ""
    try:
        return _box().decrypt(str(sealed).encode("ascii", "ignore")).decode()
    except (InvalidToken, ValueError):
        return ""
