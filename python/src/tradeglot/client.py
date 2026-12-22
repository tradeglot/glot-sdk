"""The TradeGlot client."""
from __future__ import annotations

import itertools
import json
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Literal, TypeVar
from urllib.parse import quote, urlencode

from ._convert import read, write
from ._http import Http
from .auth import ID_URL, Session
from .errors import ApiError, AuthError, ToolError, TradeGlotError
from .generated import types as t

T = TypeVar("T")
Timeframe = Literal["M1", "M5", "M15", "M30", "H1", "H4", "D1"]
Impact = Literal["low", "medium", "high"]
Sort = Literal["new", "name", "used"]

_PROTOCOL = "2026-07-28"
# These only read, so a lost answer is safe to ask for again; an unknown tool is not retried.
_READS = re.compile(r"$|(glot_)?(compile_check|convert_code|run_tests)$|market_|risk_check_order$|account_(list|get)_")


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]


class _Calls:
    """Sends tool calls with the person's sign-in."""

    def __init__(self, http: Http, auth: Session | str | None, hub: str, public: str) -> None:
        self._http, self._auth, self._hub, self._public = http, auth, hub, public
        self._ids = itertools.count(1)

    def tool(self, name: str, args: dict[str, Any] | None = None) -> Any:
        return _data(name, self.hosted("tools/call", {"name": name, "arguments": args or {}}))

    def glot(self, name: str, args: dict[str, Any]) -> Any:
        if self._auth:
            return self.tool(f"glot_{name}", args)
        return _data(name, self._rpc(f"{self._public}/api/mcp", "tools/call", {"name": name, "arguments": args}))

    def hosted(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        """A signed-in call; a session whose token was refused gets one refresh and one more try."""
        url, auth = f"{self._hub}/mcp", self._auth
        if not auth:
            raise AuthError(401, "sign_in_required", "this call needs `auth`: sign in, or pass an API token")
        if isinstance(auth, str):
            return self._rpc(url, method, params, auth)
        token = auth.access_token()
        try:
            return self._rpc(url, method, params, token)
        except AuthError:
            return self._rpc(url, method, params, auth.access_token(rejected=token))

    def _rpc(self, url: str, method: str, params: dict[str, Any], token: str | None = None) -> dict[str, Any]:
        headers = {"content-type": "application/json", "mcp-protocol-version": _PROTOCOL}
        if token:
            headers["authorization"] = f"Bearer {token}"
        body = json.dumps({"jsonrpc": "2.0", "id": next(self._ids), "method": method, "params": params}).encode()
        answer = self._http.json(url, body, headers, once=not _READS.match(params.get("name", "")))
        if not isinstance(answer, dict):
            raise TradeGlotError("the server sent an answer that is not JSON-RPC")
        return answer


def _data(tool: str, reply: dict[str, Any]) -> Any:
    if error := reply.get("error"):
        message = str(error.get("message", ""))
        hint = "; the sign-in may lack the scope this tool needs" if message.startswith("unknown tool") else ""
        raise ApiError(200, str(error.get("code")), message + hint)
    result = reply.get("result") or {}
    if result.get("isError"):
        text = next((c.get("text") for c in result.get("content", []) if c.get("type") == "text"), None)
        raise ToolError(tool, text or "the tool failed")
    if "structuredContent" not in result:
        raise TradeGlotError(f"{tool} sent an answer without data")
    return result["structuredContent"]


class Glot:
    """Glot code tools. They work without an account, with a lower limit."""

    def __init__(self, calls: _Calls) -> None:
        self._calls = calls

    def check(self, source: str) -> t.CheckResult:
        """Checks Glot source: findings with ``GLT-`` codes, and a strategy's portability score."""
        return read(t.CheckResult, self._calls.glot("compile_check", {"source": source}))

    def convert_pine(self, source: str) -> t.Conversion:
        """Converts Pine Script v4, v5 or v6 to Glot. Read ``items`` before you use the result."""
        return read(t.Conversion, self._calls.glot("convert_code", {"source": source, "from": "pine"}))

    def run_tests(self, source: str, name: str | None = None) -> t.TestRun:
        """Runs the ``test`` blocks of Glot source, all or one by name."""
        args = {"source": source} if name is None else {"source": source, "name": name}
        return read(t.TestRun, self._calls.glot("run_tests", args))


class Market:
    """TradeGlot reference prices (scope ``market:read``). Not broker quotes, not advice."""

    def __init__(self, calls: _Calls) -> None:
        self._calls = calls

    def symbols(self) -> list[t.MarketSymbol]:
        return read(t.SymbolList, self._calls.tool("market_list_symbols")).symbols

    def quote(self, symbol: str) -> t.Quote:
        return read(t.Quote, self._calls.tool("market_get_quote", {"symbol": symbol}))

    def candles(self, symbol: str, timeframe: Timeframe = "H1", limit: int = 100) -> t.CandleSeries:
        """Up to 500 candles, oldest first; the last one can still be running."""
        return read(t.CandleSeries, self._calls.tool("market_get_candles", {"symbol": symbol, "timeframe": timeframe, "limit": limit}))


class Risk:
    """The person's money rules (scope ``market:read``)."""

    def __init__(self, calls: _Calls) -> None:
        self._calls = calls

    def check_order(self, draft: t.OrderDraft) -> t.OrderCheck:
        """Checks a draft order. It only checks: nothing is sent."""
        for name in ("lots", "entry", "equity", "sl", "tp", "unit", "today_pnl", "peak_equity"):
            if not isinstance(getattr(draft, name), (Decimal, type(None))):
                raise TypeError(f"{name}: use Decimal, for example Decimal('4116.40')")
        return read(t.OrderCheck, self._calls.tool("risk_check_order", write(draft)))


class Account:
    """The person's connected accounts, read only (scope ``account:read``)."""

    def __init__(self, calls: _Calls) -> None:
        self._calls = calls

    def connections(self) -> t.ConnectionList:
        return read(t.ConnectionList, self._calls.tool("account_list_connections"))

    def balances(self, venue: str) -> t.BalanceList:
        return read(t.BalanceList, self._calls.tool("account_get_balances", {"venue": venue}))

    def positions(self) -> list[t.Terminal]:
        """Linked MetaTrader 5 terminals with their open positions."""
        return read(t.PositionList, self._calls.tool("account_get_positions")).accounts


class Calendar:
    """Economic calendar: official release dates. No account needed."""

    def __init__(self, http: Http, base: str) -> None:
        self._http, self._base = http, base

    def get(self, start: date | None = None, end: date | None = None, currencies: Sequence[str] = (), impact: Impact | None = None) -> t.Calendar:
        """Default range: yesterday to 14 days ahead; at most 100 days. ``impact`` is the lowest to include."""
        query = _query({"from": _day(start), "to": _day(end), "currencies": ",".join(currencies) or None, "impact": impact})
        return read(t.Calendar, self._http.json(f"{self._base}/api/feed/v1/calendar{query}"))


class Scripts:
    """The community script library. No account needed."""

    def __init__(self, http: Http, base: str) -> None:
        self._http, self._base = http, base

    def list(self, q: str | None = None, kind: str | None = None, sort: Sort = "new", page: int = 0) -> t.ScriptPage:
        """One page of up to 30 scripts; ``page`` starts at 0."""
        return read(t.ScriptPage, self._http.json(f"{self._base}/scripts{_query({'q': q, 'kind': kind, 'sort': sort, 'page': page})}"))

    def all(self, q: str | None = None, kind: str | None = None, sort: Sort = "new") -> Iterator[t.Script]:
        """Every matching script, page after page."""
        for page in itertools.count():
            answer = self.list(q, kind, sort, page)
            yield from answer.scripts
            if not answer.more or not answer.scripts:
                return

    def get(self, owner: str, slug: str) -> t.ScriptDetail:
        return read(t.ScriptDetail, self._http.json(self._at(owner, slug))["script"])

    def source(self, owner: str, slug: str, version: int | None = None) -> t.ScriptSource:
        """Source of an open script. Keep its license and author when you use it."""
        return read(t.ScriptSource, self._http.json(f"{self._at(owner, slug)}/source{_query({'version': version})}"))

    def _at(self, owner: str, slug: str) -> str:
        return f"{self._base}/scripts/{quote(owner, safe='')}/{quote(slug, safe='')}"


class Tools:
    """The hosted tools as they are, for tools this SDK has no method for yet."""

    def __init__(self, calls: _Calls) -> None:
        self._calls = calls

    def list(self) -> list[Tool]:
        tools = (self._calls.hosted("tools/list", {}).get("result") or {}).get("tools", [])
        return [Tool(x["name"], x.get("description", ""), x.get("inputSchema", {})) for x in tools]

    def call(self, name: str, args: dict[str, Any] | None = None) -> Any:
        """Calls a tool by its full name and returns its data as the server sent it."""
        return self._calls.tool(name, args)


class TradeGlot:
    """Client for TradeGlot. Without ``auth`` it reaches the Glot code tools, the calendar and the
    script library. ``auth`` is a ``Session``, or an API token from the person's account (Glot code
    tools only). Nothing in it places, changes or cancels an order, or moves funds.
    """

    def __init__(self, auth: Session | str | None = None, *, timeout: float = 30, max_retries: int = 2,
                 hub_url: str = "https://mcp.tradeglot.com", id_url: str = ID_URL,
                 public_url: str = "https://studio-preview.tradeglot.com") -> None:
        http = Http(timeout, max_retries)
        calls = _Calls(http, auth, hub_url.rstrip("/"), public_url.rstrip("/"))
        self.glot = Glot(calls)
        self.market = Market(calls)
        self.risk = Risk(calls)
        self.account = Account(calls)
        self.calendar = Calendar(http, public_url.rstrip("/"))
        self.scripts = Scripts(http, id_url.rstrip("/"))
        self.tools = Tools(calls)


def _query(values: dict[str, Any]) -> str:
    kept = {k: v for k, v in values.items() if v is not None}
    return f"?{urlencode(kept)}" if kept else ""


def _day(v: date | None) -> str | None:
    if isinstance(v, datetime):
        if v.tzinfo is None:
            raise ValueError("give the time a zone, for example datetime.now(timezone.utc)")
        return v.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return v.isoformat() if v else None
