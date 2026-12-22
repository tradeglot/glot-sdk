import json
import threading
import time
import urllib.request
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from conftest import METHODS, SPEC

from tradeglot import ApiError, AuthError, OrderDraft, Session, Tokens, ToolError, TradeGlot, TradeGlotError, types
from tradeglot._convert import read


def client(url, auth=None, **more):
    return TradeGlot(auth, **{"hub_url": url, "id_url": url, "public_url": url, **more})


def requests(url):
    return json.load(urllib.request.urlopen(f"{url}/requests"))


@pytest.mark.parametrize("method", METHODS)
def test_every_tool_of_the_contract_has_a_method(url, method):
    group, name = method.split(".")
    assert callable(getattr(getattr(client(url), group), name))


@pytest.mark.parametrize("name", SPEC["components"]["schemas"])
def test_every_example_of_the_contract_is_read(name):
    read(getattr(types, name), SPEC["components"]["schemas"][name]["example"])


@pytest.mark.parametrize("auth", [None, "test-token"])
def test_code_tools(url, auth):
    c = client(url, auth)
    assert c.glot.check("glot 0.3").portability.score == 85
    assert c.glot.convert_pine("//@version=6").line_map == [[2, 3], [3, 5]]
    assert c.glot.run_tests("glot 0.3", "doubles").passed == 1


def test_prices_are_decimals_and_times_are_utc(url):
    m = client(url, "test-token").market
    assert m.symbols()[0].tick_size == Decimal("0.01")
    q = m.quote("XAUUSD")
    assert str(q.price) == "4116.40"
    assert q.time == datetime(2026, 12, 22, 12, 44, tzinfo=timezone.utc)
    assert m.candles("XAUUSD", "H1", 2).candles[1].close == Decimal("4110.02")


def test_risk_check(url):
    r = client(url, "test-token").risk
    draft = OrderDraft(symbol="XAUUSD", side="BUY", lots=Decimal("0.10"), entry=Decimal("4116.40"), sl=Decimal("4106.40"),
                       equity=Decimal("1E+4"), unit=Decimal(100), open_orders=0)
    check = r.check_order(draft)
    assert check.ok and isinstance(check.risk, Decimal) and check.rules.max_risk_pct == 1
    with pytest.raises(TypeError, match="lots"):
        r.check_order(OrderDraft(symbol="X", side="BUY", lots=0.1, entry=Decimal(1), equity=Decimal(1)))


def test_account(url):
    a = client(url, "test-token").account
    assert a.connections().connected[0].venue == "coinbase"
    assert a.balances("binance").accounts[0].free == Decimal("0.25")
    position = a.positions()[0].positions[0]
    assert position.open_price == Decimal("4116.40") and position.target is None


def test_calendar_and_scripts(url):
    c = client(url, "test-token")
    assert c.calendar.get(date(2026, 12, 22), currencies=["USD", "EUR"], impact="high").events[0].kind == "us_gdp"
    assert requests(url)[-1]["query"] == {"from": "2026-12-22", "currencies": "USD,EUR", "impact": "high"}
    with pytest.raises(ValueError):
        c.calendar.get(datetime(2026, 12, 22))
    assert len(list(c.scripts.all())) == 2
    assert c.scripts.get("lan", "ema-ribbon").versions[0].version == 2
    assert c.scripts.source("lan", "ema-ribbon", 2).source.startswith("glot 0.3")
    with pytest.raises(ApiError) as e:
        c.scripts.source("lan", "hidden")
    assert (e.value.status, e.value.code) == (403, "code_hidden")
    assert all(r["authorization"] is None for r in requests(url)), "the token goes to the hub only"


def test_errors_and_retry(url):
    c = client(url, "test-token")
    with pytest.raises(ToolError, match="NOPE"):
        c.market.quote("NOPE")
    assert c.market.quote("BUSY").status == "live", "a 429 is tried again"
    with pytest.raises(AuthError):
        client(url).market.symbols()
    with pytest.raises(AuthError):
        client(url, "wrong").market.symbols()
    with pytest.raises(ApiError, match="scope"):
        c.tools.call("market_nope")
    with pytest.raises(TradeGlotError, match="could not be reached"):
        client(url, public_url="http://127.0.0.1:1", max_retries=0).calendar.get()
    assert "market_get_quote" in [x.name for x in c.tools.list()]


def test_threads_refresh_a_session_once(url):
    saved = []
    tokens = Tokens("old", "test-refresh", time.time() + 3600, "market:read")
    c = client(url, Session("tgc_example", tokens, saved.append, id_url=url))
    answers = []
    threads = [threading.Thread(target=lambda: answers.append(c.market.quote("XAUUSD"))) for _ in range(5)]
    [x.start() for x in threads]
    [x.join() for x in threads]
    assert len(answers) == 5
    assert [s.refresh_token for s in saved] == ["test-refresh-2"]
    assert "test-refresh" not in repr(saved)
    with pytest.raises(AuthError):
        Session("tgc_example", Tokens("old", "test-refresh", 0, ""), id_url=url).access_token()
