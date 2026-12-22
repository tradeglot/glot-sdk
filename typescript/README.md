# TradeGlot SDK for TypeScript

Node 20+ or a browser, no dependencies. Beta: `npm install @tradeglotnpm/sdk`. Guide: [How do I use TradeGlot from TypeScript, Python or Go?](https://tradeglot.com/docs/partners/use-the-tradeglot-sdk/)

```ts
import { TradeGlot } from "@tradeglotnpm/sdk";

const tradeglot = new TradeGlot(); // no account needed for these
const { ok, diagnostics } = await tradeglot.glot.check(source);
const { glot, items } = await tradeglot.glot.convertPine(pineSource);
const { events } = await tradeglot.calendar.get({ currencies: ["USD"], impact: "high" });
```

With a signed-in person ([complete example](https://github.com/tradeglot/glot-sdk/blob/main/typescript/examples/sign-in.ts)):

```ts
const session = new Session({ clientId, tokens, onTokens: saveTokens });
const tradeglot = new TradeGlot({ auth: session });

const quote = await tradeglot.market.quote("XAUUSD"); // quote.price is text: "4116.40"
const { candles } = await tradeglot.market.candles("XAUUSD", { timeframe: "H1", limit: 200 });
const check = await tradeglot.risk.checkOrder({
  symbol: "XAUUSD", side: "BUY", lots: "0.10", entry: "4116.40", sl: "4106.40", equity: "10000", unit: "100",
});
```

`checkOrder` only checks; nothing is sent.

## Errors

| Class | Meaning |
| --- | --- |
| `AuthError` | The person has to sign in (again) |
| `ToolError` | The tool could not answer, for example an unknown symbol; the message is for people |
| `ApiError` | The API refused; see `status`, `code` and `retryAfter` (seconds) |
| `TradeGlotError` | Base of all of them; also a lost connection or a timeout |

Prices are TradeGlot reference prices, not broker quotes. Information only, not investment advice. Trading involves a high risk of losing money. License: Apache 2.0.
