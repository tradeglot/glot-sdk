# TradeGlot SDK for Python

Python 3.11+, no dependencies, typed. Beta: `pip install tradeglot`. Guide: [How do I use TradeGlot from TypeScript, Python or Go?](https://tradeglot.com/docs/partners/use-the-tradeglot-sdk/)

```python
from tradeglot import TradeGlot

client = TradeGlot()  # no account needed for these
check = client.glot.check(source)
result = client.glot.convert_pine(pine_source)
events = client.calendar.get(currencies=["USD"], impact="high").events
```

With a signed-in person ([complete example](https://github.com/tradeglot/glot-sdk/blob/main/python/examples/sign_in.py)):

```python
from decimal import Decimal
from tradeglot import OrderDraft, Session, TradeGlot

client = TradeGlot(Session(client_id, tokens, on_tokens=save_tokens))

quote = client.market.quote("XAUUSD")            # quote.price is a Decimal, quote.time is UTC
series = client.market.candles("XAUUSD", "H1", limit=200)
check = client.risk.check_order(OrderDraft(
    symbol="XAUUSD", side="BUY", lots=Decimal("0.10"), entry=Decimal("4116.40"),
    sl=Decimal("4106.40"), equity=Decimal(10_000), unit=Decimal(100)))
```

`check_order` only checks; nothing is sent. A client and its session can be shared between threads.

## Errors

| Class | Meaning |
| --- | --- |
| `AuthError` | The person has to sign in (again) |
| `ToolError` | The tool could not answer, for example an unknown symbol; the message is for people |
| `ApiError` | The API refused; see `status`, `code` and `retry_after` (seconds) |
| `TradeGlotError` | Base of all of them; also a lost connection or a timeout |

Prices are TradeGlot reference prices, not broker quotes. Information only, not investment advice. Trading involves a high risk of losing money. License: Apache 2.0.
