"""Errors of the TradeGlot SDK."""
from __future__ import annotations


class TradeGlotError(Exception):
    """Base of every error this SDK raises on purpose."""


class ApiError(TradeGlotError):
    """The API refused a request.

    ``status`` is the HTTP status (200 for an error inside a JSON-RPC reply), ``code`` the API's own
    code, ``retry_after`` the seconds to wait when the API said so.
    """

    def __init__(self, status: int, code: str, message: str, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.retry_after = status, code, retry_after


class AuthError(ApiError):
    """Sign-in is missing, expired or was revoked: the person has to sign in again."""


class ToolError(TradeGlotError):
    """A tool ran and could not answer, for example an unknown symbol. The message is for people."""

    def __init__(self, tool: str, message: str) -> None:
        super().__init__(message)
        self.tool = tool
