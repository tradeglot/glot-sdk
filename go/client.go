// Package tradeglot is the Go SDK for TradeGlot: Glot code tools, reference prices, checks against
// the person's money rules and read-only account data. Nothing in it places, changes or cancels an
// order, or moves funds. Prices are TradeGlot reference prices, not broker quotes, and not advice.
package tradeglot

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"regexp"
	"strconv"
	"strings"
	"sync/atomic"
)

const protocol = "2026-07-28"

// These only read, so a lost answer is safe to ask for again; an unknown tool is not retried.
var reads = regexp.MustCompile(`^$|^(glot_)?(compile_check|convert_code|run_tests)$|^market_|^risk_check_order$|^account_(list|get)_`)

// Client calls TradeGlot. It is safe for concurrent use.
type Client struct {
	http              transport
	session           *Session
	apiToken          string
	hub, id, publicAt string
	calls             atomic.Int64
}

// Option changes a Client.
type Option func(*Client)

// WithSession signs calls in as the person of s.
func WithSession(s *Session) Option { return func(c *Client) { c.session = s } }

// WithAPIToken uses an API token from the person's account. It covers the Glot code tools only.
func WithAPIToken(token string) Option { return func(c *Client) { c.apiToken = token } }

// WithHTTPClient sets the HTTP client; the default has a 30 second time limit.
func WithHTTPClient(h *http.Client) Option { return func(c *Client) { c.http.client = h } }

// WithMaxRetries sets the extra tries after 429, 502, 503, 504 or a lost connection; the default is 2.
func WithMaxRetries(n int) Option { return func(c *Client) { c.http.retries = n } }

// WithBaseURLs points the client at other hosts, for tests: the hub, TradeGlot ID and the public parts.
func WithBaseURLs(hub, id, public string) Option {
	return func(c *Client) {
		c.hub, c.id, c.publicAt = strings.TrimRight(hub, "/"), strings.TrimRight(id, "/"), strings.TrimRight(public, "/")
	}
}

// New returns a client. Without sign-in it reaches the Glot code tools, the calendar and the
// script library.
func New(options ...Option) *Client {
	c := &Client{
		http: transport{client: defaultHTTPClient(), retries: 2},
		hub:  "https://mcp.tradeglot.com", id: defaultIDURL, publicAt: "https://studio-preview.tradeglot.com",
	}
	for _, o := range options {
		o(c)
	}
	return c
}

type rpcReply struct {
	Result *struct {
		StructuredContent json.RawMessage `json:"structuredContent"`
		Content           []struct{ Type, Text string }
		IsError           bool
		Tools             []Tool
	}
	Error *struct {
		Code    int
		Message string
	}
}

// Tool describes one hosted tool.
type Tool struct {
	Name        string          `json:"name"`
	Description string          `json:"description"`
	InputSchema json.RawMessage `json:"inputSchema"`
}

// ListTools lists the hosted tools the sign-in can use.
func (c *Client) ListTools(ctx context.Context) ([]Tool, error) {
	r, err := c.hosted(ctx, "tools/list", "", nil)
	if err != nil {
		return nil, err
	}
	if r.Result == nil {
		return nil, errors.New("tradeglot: the server sent no tool list")
	}
	return r.Result.Tools, nil
}

// CallTool calls a hosted tool by its full name and decodes its data into out. Use it for tools
// this SDK has no method for yet.
func (c *Client) CallTool(ctx context.Context, name string, args, out any) error {
	r, err := c.hosted(ctx, "tools/call", name, args)
	if err != nil {
		return err
	}
	return r.data(name, out)
}

// glot calls a Glot code tool: on the hub when signed in, else on the public endpoint.
func (c *Client) glot(ctx context.Context, name string, args, out any) error {
	if c.session != nil || c.apiToken != "" {
		return c.CallTool(ctx, "glot_"+name, args, out)
	}
	r, err := c.rpc(ctx, c.publicAt+"/api/mcp", "tools/call", name, args, "")
	if err != nil {
		return err
	}
	return r.data(name, out)
}

// hosted makes a signed-in call; a session whose token was refused gets one refresh and one more try.
func (c *Client) hosted(ctx context.Context, method, name string, args any) (*rpcReply, error) {
	at := c.hub + "/mcp"
	if c.session == nil {
		if c.apiToken == "" {
			return nil, &APIError{Status: http.StatusUnauthorized, Code: "sign_in_required", Message: "this call needs WithSession or WithAPIToken"}
		}
		return c.rpc(ctx, at, method, name, args, c.apiToken)
	}
	token, err := c.session.accessToken(ctx, "")
	if err != nil {
		return nil, err
	}
	r, err := c.rpc(ctx, at, method, name, args, token)
	var refused *APIError
	if !errors.As(err, &refused) || refused.Status != http.StatusUnauthorized {
		return r, err
	}
	if token, err = c.session.accessToken(ctx, token); err != nil {
		return nil, err
	}
	return c.rpc(ctx, at, method, name, args, token)
}

func (c *Client) rpc(ctx context.Context, at, method, name string, args any, token string) (*rpcReply, error) {
	params := map[string]any{}
	if name != "" {
		if args == nil {
			args = struct{}{}
		}
		params = map[string]any{"name": name, "arguments": args}
	}
	body, err := json.Marshal(map[string]any{"jsonrpc": "2.0", "id": c.calls.Add(1), "method": method, "params": params})
	if err != nil {
		return nil, err
	}
	header := map[string]string{"Content-Type": "application/json", "Mcp-Protocol-Version": protocol}
	if token != "" {
		header["Authorization"] = "Bearer " + token
	}
	var out rpcReply
	if err := c.http.do(ctx, request{method: "POST", url: at, body: body, header: header, once: !reads.MatchString(name)}, &out); err != nil {
		return nil, err
	}
	return &out, nil
}

func (r *rpcReply) data(tool string, out any) error {
	if r.Error != nil {
		message := r.Error.Message
		if strings.HasPrefix(message, "unknown tool") {
			message += "; the sign-in may lack the scope this tool needs"
		}
		return &APIError{Status: http.StatusOK, Code: strconv.Itoa(r.Error.Code), Message: message}
	}
	if r.Result == nil {
		return fmt.Errorf("tradeglot: %s sent an answer without data", tool)
	}
	if r.Result.IsError {
		for _, c := range r.Result.Content {
			if c.Type == "text" && c.Text != "" {
				return &ToolError{Tool: tool, Message: c.Text}
			}
		}
		return &ToolError{Tool: tool, Message: "the tool failed"}
	}
	if len(r.Result.StructuredContent) == 0 {
		return fmt.Errorf("tradeglot: %s sent an answer without data", tool)
	}
	if err := json.Unmarshal(r.Result.StructuredContent, out); err != nil {
		return fmt.Errorf("tradeglot: unexpected answer from %s: %w", tool, err)
	}
	return nil
}
