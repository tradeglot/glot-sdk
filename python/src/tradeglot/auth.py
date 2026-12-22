"""Sign-in with TradeGlot ID: OAuth 2.1 with PKCE."""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from typing import Any, Literal
from urllib.parse import parse_qs, urlencode, urlsplit

from ._convert import read
from ._http import Http
from .errors import ApiError, AuthError, TradeGlotError
from .generated.types import ClientRegistration, TokenResponse

ID_URL = "https://id.tradeglot.com"

# code: Glot tools. market:read: prices and money-rule checks. account:read: balances and positions
# of the venues the person connected, read only. No scope can place orders or move funds.
Scope = Literal["code", "market:read", "account:read"]


@dataclass(frozen=True)
class Tokens:
    access_token: str
    refresh_token: str
    expires_at: float  # Unix time in seconds
    scope: str

    def __repr__(self) -> str:
        return f"Tokens(scope={self.scope!r}, expires_at={self.expires_at})"

    def to_dict(self) -> dict[str, Any]:
        """For storing; ``Tokens(**saved)`` reads it back. Holds secrets."""
        return asdict(self)


@dataclass(frozen=True)
class SignIn:
    url: str  # open this in the person's browser
    state: str  # keep both until the person comes back, then pass them to finish_sign_in
    code_verifier: str


def _http(timeout: float) -> Http:
    return Http(timeout, 2)


def register_app(name: str, redirect_uris: Sequence[str], *, id_url: str = ID_URL, timeout: float = 30) -> ClientRegistration:
    """Registers your app once. Store the returned ``client_id`` and reuse it on every start."""
    body = {"client_name": name, "redirect_uris": list(redirect_uris), "token_endpoint_auth_method": "none"}
    answer = _http(timeout).json(f"{id_url}/oauth/register", json.dumps(body).encode(), {"content-type": "application/json"}, once=True)
    return read(ClientRegistration, answer)


def start_sign_in(client_id: str, redirect_uri: str, scopes: Sequence[Scope] = ("code", "market:read"), *, id_url: str = ID_URL) -> SignIn:
    """The address to open, and what to keep until the person comes back."""
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    query = urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri, "scope": " ".join(scopes),
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})
    return SignIn(f"{id_url}/oauth/authorize?{query}", state, verifier)


def finish_sign_in(client_id: str, redirect_uri: str, callback_url: str, sign_in: SignIn, *, id_url: str = ID_URL, timeout: float = 30) -> Tokens:
    """Turns the address the person was sent back to into tokens. Checks ``state`` and the issuer."""
    back = {k: v[0] for k, v in parse_qs(urlsplit(callback_url).query).items()}
    if not secrets.compare_digest(back.get("state", "").encode(), sign_in.state.encode()):
        raise TradeGlotError("the sign-in answer does not belong to this request (state differs)")
    if error := back.get("error"):
        raise AuthError(400, error, "the person did not allow access" if error == "access_denied" else f"sign-in failed: {error}")
    if back.get("iss", id_url) != id_url:
        raise TradeGlotError("the sign-in answer comes from another server")
    return _token_request(id_url, timeout, {
        "grant_type": "authorization_code", "client_id": client_id, "redirect_uri": redirect_uri,
        "code": back.get("code", ""), "code_verifier": sign_in.code_verifier})


def _token_request(id_url: str, timeout: float, form: dict[str, str]) -> Tokens:
    try:
        # Never retried: a code works once, and a refresh token sent twice ends the whole grant.
        answer = _http(timeout).json(f"{id_url}/oauth/token", urlencode(form).encode(), once=True)
    except ApiError as e:
        if e.code == "invalid_grant":
            raise AuthError(e.status, e.code, str(e)) from None
        raise
    t = read(TokenResponse, answer)
    return Tokens(t.access_token, t.refresh_token, time.time() + t.expires_in, t.scope)


class Session:
    """A signed-in person; refreshes the access token when needed. Safe to share between threads.

    Use one Session per grant: each refresh replaces the refresh token, and two copies refreshing
    on their own end the grant. ``on_tokens`` runs after every refresh, before the new token is
    used: store the tokens there.
    """

    def __init__(self, client_id: str, tokens: Tokens, on_tokens: Callable[[Tokens], None] | None = None, *,
                 id_url: str = ID_URL, timeout: float = 30) -> None:
        self.client_id, self.tokens = client_id, tokens
        self._save, self._id_url, self._timeout = on_tokens, id_url, timeout
        self._lock = threading.Lock()

    def access_token(self, rejected: str | None = None) -> str:
        """A token good for at least another minute. ``rejected``: one the API just refused."""
        with self._lock:
            if self.tokens.access_token == rejected or time.time() >= self.tokens.expires_at - 60:
                self.tokens = _token_request(self._id_url, self._timeout, {
                    "grant_type": "refresh_token", "client_id": self.client_id, "refresh_token": self.tokens.refresh_token})
                if self._save:
                    self._save(self.tokens)
            return self.tokens.access_token

    def revoke(self) -> None:
        """Signs out: the access and refresh tokens stop working."""
        _http(self._timeout).json(f"{self._id_url}/oauth/revoke", urlencode({"token": self.tokens.refresh_token}).encode())
