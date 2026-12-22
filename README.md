<!-- tradeglot:header -->
<div align="center">

# Glot SDK

**TypeScript, Python and Go libraries for TradeGlot: Glot code tools, reference prices, risk checks and read-only account data.**

[tradeglot.com](https://tradeglot.com) · [Language spec](https://github.com/tradeglot/glot-spec) · [All repositories](https://github.com/tradeglot)

</div>
<!-- /tradeglot:header -->

> **Status: beta, not published yet.** The SDKs work against the live API from this repository; the packages are not on npm or PyPI yet. Names can change before 1.0.

```python
from tradeglot import TradeGlot

client = TradeGlot()
result = client.glot.convert_pine('//@version=6\nindicator("EMA")\nplot(ta.ema(close, 20))\n')
print(result.glot)
```

| SDK | Needs | Guide |
| --- | --- | --- |
| TypeScript | Node 20+, or a browser | [typescript/](typescript/README.md) |
| Python | 3.11+ | [python/](python/README.md) |
| Go | 1.23+ | [go/](go/README.md) |

None of them has a dependency at run time.

## What you can do

| Part | What it does | Sign-in |
| --- | --- | --- |
| `glot` | Check Glot source, convert Pine Script v4 to v6, run `test` blocks | Not needed; a lower limit without it |
| `calendar` | Official release dates of statistics and central bank decisions | Not needed |
| `scripts` | Search the community library and read open scripts | Not needed |
| `market` | TradeGlot reference prices: symbols, last price, candles | `market:read` |
| `risk` | Check a draft order against the person's money rules | `market:read` |
| `account` | Connected venues, balances, MetaTrader 5 positions, read only | `account:read` |
| webhooks | Check the signature of an event (draft standard; TradeGlot sends none yet) | |

**No method places, changes or cancels an order, or moves funds.** `risk` only answers whether a draft fits the rules.

## Sign-in

People sign in with their own TradeGlot account in the browser (OAuth 2.1 with PKCE):

1. Register your app once and store its client id.
2. Send the person to the sign-in address. They see what your app asks for and allow it.
3. Turn the address they come back to into tokens, and make a session. It refreshes the tokens by itself; store them every time it tells you to.

Each SDK has a complete example: [TypeScript](typescript/examples/sign-in.ts), [Python](python/examples/sign_in.py), [Go](go/examples/signin/main.go). Use one session per sign-in: a refresh token works once, and using an old one again ends the sign-in.

An API token from a TradeGlot account also works, for the `glot` part only.

## Good to know

- **Prices** are TradeGlot reference prices, not broker quotes; your broker's prices can differ. Prices and amounts keep every digit and never pass through a float.
- **Limits:** 60 calls a minute per signed-in person. Reads are tried again after a short wait; a wait above 10 seconds comes back to you as an error that says how long.
- **Browsers:** signed-in calls and `glot` work from a web page. `calendar` and `scripts` need a server.
- **Risk:** information only, not investment advice. Trading involves a high risk of losing money.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) · [Design](docs/plan.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

License: Apache 2.0. Contributions need a signed [CLA](CLA.md). Names and logos: [TRADEMARKS.md](TRADEMARKS.md).
