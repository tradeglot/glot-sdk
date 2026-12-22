package tradeglot

import (
	"bufio"
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"os/exec"
	"reflect"
	"strings"
	"sync"
	"testing"
	"time"
)

var (
	mockURL string
	spec    struct {
		Paths map[string]struct {
			Post struct {
				Tools []struct{ Method string } `json:"x-tools"`
			}
		}
		Components struct {
			Schemas map[string]struct{ Example json.RawMessage }
		}
	}
	ctx = context.Background()
)

// TestMain starts scripts/mock_server.py, the same stand-in the other SDKs are tested with.
func TestMain(m *testing.M) {
	text, err := os.ReadFile("../openapi/generated/tradeglot.json")
	if err != nil {
		panic(err)
	}
	if err := json.Unmarshal(text, &spec); err != nil {
		panic(err)
	}
	cmd := exec.Command("python3", "../scripts/mock_server.py")
	stdin, _ := cmd.StdinPipe()
	stdout, _ := cmd.StdoutPipe()
	if err := cmd.Start(); err != nil {
		panic(err)
	}
	line, _ := bufio.NewReader(stdout).ReadString('\n')
	mockURL = strings.TrimSpace(line)
	code := m.Run()
	stdin.Close()
	_ = cmd.Wait()
	os.Exit(code)
}

func newTest(o ...Option) *Client {
	return New(append([]Option{WithBaseURLs(mockURL, mockURL, mockURL)}, o...)...)
}

func ok[T any](t *testing.T) func(T, error) T {
	return func(v T, err error) T {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
		return v
	}
}

func code(err error) string {
	var e *APIError
	if errors.As(err, &e) {
		return e.Code
	}
	return fmt.Sprint(err)
}

func TestEveryToolHasAMethod(t *testing.T) {
	for _, tool := range spec.Paths["/mcp"].Post.Tools {
		name := ""
		for _, part := range strings.Split(tool.Method, ".") {
			name += strings.ToUpper(part[:1]) + part[1:]
		}
		if !reflect.ValueOf(newTest()).MethodByName(name).IsValid() {
			t.Errorf("no method %s", name)
		}
	}
}

func TestExamplesAreRead(t *testing.T) {
	types := []any{CheckResult{}, Conversion{}, TestRun{}, SymbolList{}, Quote{}, CandleSeries{}, OrderDraft{}, OrderCheck{},
		ConnectionList{}, BalanceList{}, PositionList{}, Calendar{}, ScriptPage{}, ScriptDetail{}, ScriptSource{}, ClientRegistration{}, TokenResponse{}, WebhookEvent{}}
	for _, v := range types {
		kind := reflect.TypeOf(v)
		example := spec.Components.Schemas[kind.Name()].Example
		d := json.NewDecoder(strings.NewReader(string(example)))
		d.DisallowUnknownFields()
		if err := d.Decode(reflect.New(kind).Interface()); err != nil || len(example) == 0 {
			t.Errorf("%s: %v", kind.Name(), err)
		}
	}
}

func TestCodeTools(t *testing.T) {
	for _, c := range []*Client{newTest(), newTest(WithAPIToken("test-token"))} {
		if r := ok[*CheckResult](t)(c.GlotCheck(ctx, "glot 0.3")); !r.OK || r.Portability.Score != 85 {
			t.Errorf("%+v", r)
		}
		if r := ok[*Conversion](t)(c.GlotConvertPine(ctx, "//@version=6")); r.Summary.Converted != 2 {
			t.Errorf("%+v", r)
		}
		if r := ok[*TestRun](t)(c.GlotRunTests(ctx, "glot 0.3", "doubles")); r.Passed != 1 {
			t.Errorf("%+v", r)
		}
	}
}

func TestSignedInReads(t *testing.T) {
	c := newTest(WithAPIToken("test-token"))
	if s := ok[[]MarketSymbol](t)(c.MarketSymbols(ctx)); *s[0].TickSize != "0.01" {
		t.Errorf("%+v", s)
	}
	q := ok[*Quote](t)(c.MarketQuote(ctx, "XAUUSD"))
	if q.Price != "4116.40" || !q.Time.Equal(time.Date(2026, 12, 22, 12, 44, 0, 0, time.UTC)) {
		t.Errorf("%+v", q)
	}
	if s := ok[*CandleSeries](t)(c.MarketCandles(ctx, "XAUUSD", CandleOptions{Timeframe: "H1", Limit: 2})); len(s.Candles) != 2 {
		t.Errorf("%+v", s)
	}
	draft := OrderDraft{Symbol: "XAUUSD", Side: "BUY", Lots: "0.10", Entry: "4116.40", Equity: "10000", SL: Ptr(Decimal("4106.40")), OpenOrders: Ptr(int64(0))}
	if r := ok[*OrderCheck](t)(c.RiskCheckOrder(ctx, draft)); !r.OK || *r.Risk != "100" || r.Rules.MaxRiskPct != "1" {
		t.Errorf("%+v", r)
	}
	draft.Lots = "a lot"
	if _, err := c.RiskCheckOrder(ctx, draft); err == nil {
		t.Error("a size that is not a number was sent")
	}
	ok[*ConnectionList](t)(c.AccountConnections(ctx))
	if b := ok[*BalanceList](t)(c.AccountBalances(ctx, "binance")); *b.Accounts[0].Free != "0.25000000" {
		t.Errorf("%+v", b)
	}
	if p := ok[[]Terminal](t)(c.AccountPositions(ctx)); p[0].Positions[0].Target != nil {
		t.Errorf("%+v", p)
	}
}

func TestCalendarAndScripts(t *testing.T) {
	c := newTest(WithAPIToken("test-token"))
	o := CalendarOptions{From: time.Date(2026, 12, 22, 0, 0, 0, 0, time.UTC), Currencies: []string{"USD", "EUR"}, Impact: "high"}
	if r := ok[*Calendar](t)(c.Calendar(ctx, o)); r.Events[0].Kind != "us_gdp" {
		t.Errorf("%+v", r)
	}
	n := 0
	for _, err := range c.AllScripts(ctx, ScriptOptions{}) {
		if err != nil {
			t.Fatal(err)
		}
		n++
	}
	if n != 2 {
		t.Errorf("%d scripts, want one from each of two pages", n)
	}
	if s := ok[*ScriptDetail](t)(c.Script(ctx, "lan", "ema-ribbon")); s.Versions[0].Version != 2 {
		t.Errorf("%+v", s)
	}
	ok[*ScriptSource](t)(c.ScriptSource(ctx, "lan", "ema-ribbon", 2))
	if _, err := c.ScriptSource(ctx, "lan", "hidden", 0); code(err) != "code_hidden" {
		t.Error(err)
	}
	var sent []struct{ Authorization *string }
	if err := c.get(ctx, mockURL+"/requests", nil, &sent); err != nil {
		t.Fatal(err)
	}
	for _, s := range sent {
		if s.Authorization != nil {
			t.Error("the token goes to the hub only")
		}
	}
}

func TestErrorsAndRetry(t *testing.T) {
	c := newTest(WithAPIToken("test-token"))
	var tool *ToolError
	if _, err := c.MarketQuote(ctx, "NOPE"); !errors.As(err, &tool) || tool.Tool != "market_get_quote" {
		t.Error(err)
	}
	ok[*Quote](t)(c.MarketQuote(ctx, "BUSY"))
	for _, c := range []*Client{newTest(), newTest(WithAPIToken("wrong"))} {
		if _, err := c.MarketSymbols(ctx); !NeedsSignIn(err) {
			t.Error(err)
		}
	}
	if err := c.CallTool(ctx, "market_nope", nil, new(any)); code(err) != "-32602" || !strings.Contains(err.Error(), "scope") {
		t.Error(err)
	}
	calls := 0
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		calls++
		w.Header().Set("Retry-After", "60")
		w.WriteHeader(http.StatusTooManyRequests)
	}))
	defer s.Close()
	var e *APIError
	if _, err := New(WithBaseURLs(s.URL, s.URL, s.URL)).Calendar(ctx, CalendarOptions{}); !errors.As(err, &e) || e.RetryAfter != time.Minute || calls != 1 {
		t.Error(err, calls)
	}
}

func TestSessionRefreshesOnce(t *testing.T) {
	var saved []string
	app := App{ClientID: "tgc_example", IDURL: mockURL}
	old := Tokens{AccessToken: "old", RefreshToken: "test-refresh", ExpiresAt: time.Now().Add(time.Hour)}
	session := NewSession(app, old, func(t Tokens) error { saved = append(saved, t.RefreshToken); return nil })
	c := newTest(WithSession(session))
	var wg sync.WaitGroup
	for range 5 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			if _, err := c.MarketQuote(ctx, "XAUUSD"); err != nil {
				t.Error(err)
			}
		}()
	}
	wg.Wait()
	if !reflect.DeepEqual(saved, []string{"test-refresh-2"}) {
		t.Error(saved)
	}
	if _, err := newTest(WithSession(NewSession(app, Tokens{RefreshToken: "test-refresh"}, nil))).MarketSymbols(ctx); !NeedsSignIn(err) {
		t.Error(err)
	}
}

func TestSignIn(t *testing.T) {
	app := &App{RedirectURI: "http://127.0.0.1:8765/callback", IDURL: mockURL, Scopes: []string{ScopeCode, ScopeAccountRead}}
	if err := app.Register(ctx, "My tool"); err != nil {
		t.Fatal(err)
	}
	s := ok[*SignIn](t)(app.StartSignIn())
	u, _ := url.Parse(s.URL)
	sum := sha256.Sum256([]byte(s.CodeVerifier))
	if q := u.Query(); q.Get("scope") != "code account:read" || q.Get("code_challenge") != base64.RawURLEncoding.EncodeToString(sum[:]) {
		t.Error(s.URL)
	}
	tokens := ok[*Tokens](t)(app.FinishSignIn(ctx, s, url.Values{"state": {s.State}, "code": {"test-code"}, "iss": {mockURL}}))
	if tokens.AccessToken != "test-token" || time.Until(tokens.ExpiresAt) < 58*time.Minute {
		t.Errorf("%+v", tokens)
	}
	for _, bad := range []url.Values{
		{"state": {"x"}, "code": {"test-code"}},
		{"state": {s.State}, "error": {"access_denied"}},
		{"state": {s.State}, "code": {"test-code"}, "iss": {"https://evil.example"}},
	} {
		if _, err := app.FinishSignIn(ctx, s, bad); err == nil {
			t.Error(bad)
		}
	}
}

func TestWebhook(t *testing.T) {
	body := []byte(spec.Components.Schemas["WebhookEvent"].Example)
	now := time.Unix(1_797_496_200, 0)
	sign := func(secret string, at int64) string {
		m := hmac.New(sha256.New, []byte(secret))
		fmt.Fprintf(m, "%d.%s", at, body)
		return fmt.Sprintf("t=%d,v1=%s", at, hex.EncodeToString(m.Sum(nil)))
	}
	if e := ok[*WebhookEvent](t)(verifyWebhook(body, sign("new", now.Unix()), now, []string{"old", "new"})); e.Seq != 418 {
		t.Errorf("%+v", e)
	}
	for _, bad := range []string{sign("other", now.Unix()), sign("new", now.Unix()-301), ""} {
		if _, err := verifyWebhook(body, bad, now, []string{"new"}); err == nil {
			t.Errorf("accepted %q", bad)
		}
	}
}
