# TradeGlot SDK for Go

Go 1.23+, standard library only. Beta: `go get github.com/tradeglot/glot-sdk/go`. Guide: [How do I use TradeGlot from TypeScript, Python or Go?](https://tradeglot.com/docs/partners/use-the-tradeglot-sdk/)

```go
client := tradeglot.New() // no account needed for these
check, err := client.GlotCheck(ctx, source)
result, err := client.GlotConvertPine(ctx, pineSource)
calendar, err := client.Calendar(ctx, tradeglot.CalendarOptions{Currencies: []string{"USD"}, Impact: "high"})
```

With a signed-in person ([complete example](https://github.com/tradeglot/glot-sdk/blob/main/go/examples/signin/main.go)):

```go
session := tradeglot.NewSession(app, tokens, saveTokens)
client := tradeglot.New(tradeglot.WithSession(session))

quote, err := client.MarketQuote(ctx, "XAUUSD") // quote.Price is a Decimal: exact text, with Rat() for arithmetic
series, err := client.MarketCandles(ctx, "XAUUSD", tradeglot.CandleOptions{Timeframe: "H1", Limit: 200})
check, err := client.RiskCheckOrder(ctx, tradeglot.OrderDraft{
	Symbol: "XAUUSD", Side: "BUY", Lots: "0.10", Entry: "4116.40", Equity: "10000",
	SL: tradeglot.Ptr(tradeglot.Decimal("4106.40")), Unit: tradeglot.Ptr(tradeglot.Decimal("100")),
})
```

`RiskCheckOrder` only checks; nothing is sent. A client and its session are safe for concurrent use.

## Errors

- `tradeglot.NeedsSignIn(err)`: the person has to sign in (again).
- `*tradeglot.ToolError`: the tool could not answer, for example an unknown symbol; the message is for people.
- `*tradeglot.APIError`: the API refused; see `Status`, `Code` and `RetryAfter`.

Prices are TradeGlot reference prices, not broker quotes. Information only, not investment advice. Trading involves a high risk of losing money. License: Apache 2.0.
