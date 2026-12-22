package tradeglot

import (
	"context"
	"iter"
	"net/url"
	"strconv"
	"strings"
	"time"
)

// GlotCheck checks Glot source: findings with GLT- codes, and the portability score of a strategy.
// Works without an account, with a lower limit.
func (c *Client) GlotCheck(ctx context.Context, source string) (*CheckResult, error) {
	out := new(CheckResult)
	return result(out, c.glot(ctx, "compile_check", map[string]string{"source": source}, out))
}

// GlotConvertPine converts Pine Script v4, v5 or v6 to Glot. Read Items before you use the result.
// Works without an account, with a lower limit.
func (c *Client) GlotConvertPine(ctx context.Context, source string) (*Conversion, error) {
	out := new(Conversion)
	return result(out, c.glot(ctx, "convert_code", map[string]string{"source": source, "from": "pine"}, out))
}

// GlotRunTests runs the test blocks of Glot source: the one called name, or all when name is empty.
// Works without an account, with a lower limit.
func (c *Client) GlotRunTests(ctx context.Context, source, name string) (*TestRun, error) {
	args := map[string]string{"source": source}
	if name != "" {
		args["name"] = name
	}
	out := new(TestRun)
	return result(out, c.glot(ctx, "run_tests", args, out))
}

// MarketSymbols lists the symbols with a TradeGlot reference price (scope market:read).
func (c *Client) MarketSymbols(ctx context.Context) ([]MarketSymbol, error) {
	var out SymbolList
	err := c.CallTool(ctx, "market_list_symbols", nil, &out)
	return out.Symbols, err
}

// MarketQuote returns the last reference price of a symbol (scope market:read). Not a broker quote.
func (c *Client) MarketQuote(ctx context.Context, symbol string) (*Quote, error) {
	out := new(Quote)
	return result(out, c.CallTool(ctx, "market_get_quote", map[string]string{"symbol": symbol}, out))
}

// CandleOptions choose the candles of MarketCandles.
type CandleOptions struct {
	Timeframe string // M1, M5, M15, M30, H1, H4 or D1; empty means H1
	Limit     int    // up to 500; 0 means 100
}

// MarketCandles returns recent candles, oldest first (scope market:read). The last one can still be running.
func (c *Client) MarketCandles(ctx context.Context, symbol string, o CandleOptions) (*CandleSeries, error) {
	args := map[string]any{"symbol": symbol}
	if o.Timeframe != "" {
		args["timeframe"] = o.Timeframe
	}
	if o.Limit != 0 {
		args["limit"] = o.Limit
	}
	out := new(CandleSeries)
	return result(out, c.CallTool(ctx, "market_get_candles", args, out))
}

// RiskCheckOrder checks a draft order against the person's money rules (scope market:read). It only
// checks: nothing is sent.
func (c *Client) RiskCheckOrder(ctx context.Context, draft OrderDraft) (*OrderCheck, error) {
	out := new(OrderCheck)
	return result(out, c.CallTool(ctx, "risk_check_order", draft, out))
}

// AccountConnections lists the venues the person connected (scope account:read).
func (c *Client) AccountConnections(ctx context.Context) (*ConnectionList, error) {
	out := new(ConnectionList)
	return result(out, c.CallTool(ctx, "account_list_connections", nil, out))
}

// AccountBalances reads the balances of one connected venue (scope account:read).
func (c *Client) AccountBalances(ctx context.Context, venue string) (*BalanceList, error) {
	out := new(BalanceList)
	return result(out, c.CallTool(ctx, "account_get_balances", map[string]string{"venue": venue}, out))
}

// AccountPositions reads the linked MetaTrader 5 terminals with their open positions (scope account:read).
func (c *Client) AccountPositions(ctx context.Context) ([]Terminal, error) {
	var out PositionList
	err := c.CallTool(ctx, "account_get_positions", nil, &out)
	return out.Accounts, err
}

// CalendarOptions choose the events of Calendar. The default range is yesterday to 14 days ahead;
// at most 100 days.
type CalendarOptions struct {
	From, To   time.Time
	Currencies []string
	Impact     string // the lowest to include: low, medium or high
}

// Calendar returns official release dates of economic statistics and central bank decisions. No
// account needed.
func (c *Client) Calendar(ctx context.Context, o CalendarOptions) (*Calendar, error) {
	q := url.Values{}
	if !o.From.IsZero() {
		q.Set("from", o.From.UTC().Format(time.RFC3339))
	}
	if !o.To.IsZero() {
		q.Set("to", o.To.UTC().Format(time.RFC3339))
	}
	if len(o.Currencies) > 0 {
		q.Set("currencies", strings.Join(o.Currencies, ","))
	}
	if o.Impact != "" {
		q.Set("impact", o.Impact)
	}
	out := new(Calendar)
	return result(out, c.get(ctx, c.publicAt+"/api/feed/v1/calendar", q, out))
}

// ScriptOptions filter the community library.
type ScriptOptions struct {
	Query string
	Kind  string // indicator, strategy, ...
	Sort  string // new, name or used; empty means new
	Page  int    // from 0; ignored by AllScripts
}

// Scripts returns one page of up to 30 scripts from the community library. No account needed.
func (c *Client) Scripts(ctx context.Context, o ScriptOptions) (*ScriptPage, error) {
	q := url.Values{"page": {strconv.Itoa(o.Page)}}
	for k, v := range map[string]string{"q": o.Query, "kind": o.Kind, "sort": o.Sort} {
		if v != "" {
			q.Set(k, v)
		}
	}
	out := new(ScriptPage)
	return result(out, c.get(ctx, c.id+"/scripts", q, out))
}

// AllScripts goes through every matching script, page after page. It stops after an error.
func (c *Client) AllScripts(ctx context.Context, o ScriptOptions) iter.Seq2[Script, error] {
	return func(yield func(Script, error) bool) {
		for o.Page = 0; ; o.Page++ {
			page, err := c.Scripts(ctx, o)
			if err != nil {
				yield(Script{}, err)
				return
			}
			for _, s := range page.Scripts {
				if !yield(s, nil) {
					return
				}
			}
			if !page.More || len(page.Scripts) == 0 {
				return
			}
		}
	}
}

// Script returns one script with its versions.
func (c *Client) Script(ctx context.Context, owner, slug string) (*ScriptDetail, error) {
	var out struct{ Script ScriptDetail }
	return result(&out.Script, c.get(ctx, c.script(owner, slug), nil, &out))
}

// ScriptSource returns the source of an open script; version 0 means the newest. Keep its license
// and author when you use it.
func (c *Client) ScriptSource(ctx context.Context, owner, slug string, version int) (*ScriptSource, error) {
	q := url.Values{}
	if version != 0 {
		q.Set("version", strconv.Itoa(version))
	}
	out := new(ScriptSource)
	return result(out, c.get(ctx, c.script(owner, slug)+"/source", q, out))
}

func (c *Client) script(owner, slug string) string {
	return c.id + "/scripts/" + url.PathEscape(owner) + "/" + url.PathEscape(slug)
}

func (c *Client) get(ctx context.Context, at string, q url.Values, out any) error {
	if len(q) > 0 {
		at += "?" + q.Encode()
	}
	return c.http.do(ctx, request{method: "GET", url: at}, out)
}

func result[T any](v *T, err error) (*T, error) {
	if err != nil {
		return nil, err
	}
	return v, nil
}
