"""Constant-time HMAC-SHA256 webhook signature verification."""

from __future__ import annotations

import hashlib
import hmac


def compute_hmac_signature(raw_body: bytes, secret: str) -> str:
    mac = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


def verify_hmac_signature(raw_body: bytes, header_signature: str | None, secret: str) -> bool:
    if not header_signature or not secret:
        return False
    expected = compute_hmac_signature(raw_body, secret)
    provided = header_signature.strip()
    if not provided.startswith("sha256="):
        provided = f"sha256={provided}"
    return hmac.compare_digest(expected, provided)
