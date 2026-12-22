import base64
import hashlib
import hmac
import json
from urllib.parse import parse_qs, quote, urlsplit

import pytest
from conftest import SPEC

from tradeglot import AuthError, TradeGlotError, finish_sign_in, register_app, start_sign_in, verify_webhook

REDIRECT = "http://127.0.0.1:8765/callback"


def test_sign_in(url):
    app = register_app("My tool", [REDIRECT], id_url=url)
    start = start_sign_in(app.client_id, REDIRECT, ["code", "account:read"], id_url=url)
    q = {k: v[0] for k, v in parse_qs(urlsplit(start.url).query).items()}
    assert q["scope"] == "code account:read"
    assert q["code_challenge"] == base64.urlsafe_b64encode(hashlib.sha256(start.code_verifier.encode()).digest()).rstrip(b"=").decode()

    def finish(extra, state=start.state):
        return finish_sign_in(app.client_id, REDIRECT, f"{REDIRECT}?state={state}&{extra}", start, id_url=url)

    assert finish(f"code=test-code&iss={quote(url, safe='')}").access_token == "test-token"
    with pytest.raises(AuthError, match="did not allow"):
        finish("error=access_denied")
    with pytest.raises(TradeGlotError, match="another server"):
        finish("code=test-code&iss=https://evil.example")
    with pytest.raises(TradeGlotError, match="state"):
        finish("code=test-code", state="x")


def test_webhooks():
    body = json.dumps(SPEC["components"]["schemas"]["WebhookEvent"]["example"]).encode()
    now = 1_797_496_200

    def sign(secret, t=now):
        return f"t={t},v1={hmac.new(secret.encode(), f'{t}.'.encode() + body, hashlib.sha256).hexdigest()}"

    assert verify_webhook(body, sign("new"), ["old", "new"], now).seq == 418
    for args in [(body + b" ", sign("new")), (body, sign("other")), (body, sign("new", now - 301)), (body, ""), (body, "t=²,v1=é")]:
        with pytest.raises(TradeGlotError):
            verify_webhook(*args, "new", now)
