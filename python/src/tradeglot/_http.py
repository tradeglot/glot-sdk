"""HTTP with retries, on the standard library."""
from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.request
from decimal import Decimal
from http.client import HTTPException
from typing import Any
from urllib.parse import urlsplit

from .errors import ApiError, AuthError, TradeGlotError

__version__ = "0.1.0"

RETRY = {429, 502, 503, 504}
MAX_WAIT_S = 10  # a longer Retry-After is reported to the caller instead of slept through


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would carry the Authorization header to another host."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class Http:
    def __init__(self, timeout: float, max_retries: int) -> None:
        self._timeout, self._retries = timeout, max_retries
        self._open = urllib.request.build_opener(_NoRedirect).open

    def json(self, url: str, body: bytes | None = None, headers: dict[str, str] | None = None, once: bool = False) -> Any:
        """Sends a request (POST when there is a body) and returns the JSON answer; numbers with a
        fraction become ``Decimal``. ``once`` turns retries off."""
        host = urlsplit(url).netloc
        tries = 0 if once else self._retries
        attempt = 0
        while True:
            request = urllib.request.Request(url, data=body, headers={
                "accept": "application/json", "user-agent": f"glot-sdk-python/{__version__}", **(headers or {})})
            try:
                with self._open(request, timeout=self._timeout) as answer:
                    text = answer.read()
            except urllib.error.HTTPError as e:
                with e:
                    error = _error_of(e)
                if e.code not in RETRY or attempt >= tries or (error.retry_after or 0) > MAX_WAIT_S:
                    raise error from None
                wait = _backoff(attempt) if error.retry_after is None else float(error.retry_after)
            except (OSError, HTTPException) as e:
                timed_out = isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError)
                if timed_out or attempt >= tries:
                    what = "did not answer in time" if timed_out else "could not be reached"
                    raise TradeGlotError(f"{host} {what}") from e
                wait = _backoff(attempt)
            else:
                try:
                    return json.loads(text, parse_float=Decimal)
                except ValueError as e:
                    raise TradeGlotError(f"{host} sent an answer that is not JSON") from e
            time.sleep(wait)
            attempt += 1


def _error_of(e: urllib.error.HTTPError) -> ApiError:
    """Reads the error shapes the API uses: ``{error}``, OAuth's description, and problem+json."""
    try:
        body = json.loads(e.read())
    except (ValueError, OSError, HTTPException):
        body = None
    texts = {k: v for k, v in body.items() if isinstance(v, str)} if isinstance(body, dict) else {}
    code = texts.get("code") or texts.get("error") or f"http_{e.code}"
    message = next((texts[k] for k in ("error_description", "message", "detail", "error") if texts.get(k)), f"HTTP {e.code}")
    after = e.headers.get("retry-after") or ""
    kind = AuthError if e.code == 401 else ApiError
    return kind(e.code, code, message, int(after) if after.isdecimal() else None)


def _backoff(attempt: int) -> float:
    return 0.25 * 2.0**attempt * (1 + random.random())
