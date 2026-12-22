"""Signed webhooks (TGS-6 draft). TradeGlot does not send webhooks yet."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from collections.abc import Sequence
from decimal import Decimal

from ._convert import read
from .errors import TradeGlotError
from .generated.types import WebhookEvent

TOLERANCE_S = 300


def verify_webhook(raw_body: bytes, signature: str, secrets: str | Sequence[str], now: float | None = None) -> WebhookEvent:
    """Checks the ``TradeGlot-Signature`` header over the raw body and returns the event.

    Raises TradeGlotError when the signature or the time is wrong. Pass both secrets while you
    rotate. Then ignore ids you have already seen.
    """
    parts = [p.strip().partition("=") for p in signature.split(",")]
    stamp = next((v for k, _, v in parts if k == "t"), "")
    if not (stamp.isascii() and stamp.isdigit()) or abs((time.time() if now is None else now) - int(stamp)) > TOLERANCE_S:
        raise TradeGlotError("webhook: the time is missing or more than 5 minutes off")
    given = [v.encode() for k, _, v in parts if k == "v1"]
    for secret in [secrets] if isinstance(secrets, str) else secrets:
        if not secret:
            raise TradeGlotError("webhook: the secret is empty")
        mac = hmac.new(secret.encode(), stamp.encode() + b"." + raw_body, hashlib.sha256).hexdigest().encode()
        if any(hmac.compare_digest(mac, g) for g in given):
            return read(WebhookEvent, json.loads(raw_body, parse_float=Decimal))
    raise TradeGlotError("webhook: the signature does not match")
