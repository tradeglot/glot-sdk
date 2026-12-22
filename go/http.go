package tradeglot

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math/rand/v2"
	"net/http"
	"strconv"
	"time"
)

// Version of this SDK.
const Version = "0.1.0"

// A longer Retry-After is reported to the caller instead of slept through.
const maxWait = 10 * time.Second

const maxBody = 64 << 20

type transport struct {
	client  *http.Client
	retries int
}

type request struct {
	method, url string
	body        []byte
	header      map[string]string
	once        bool // never sent again
}

func defaultHTTPClient() *http.Client { return &http.Client{Timeout: 30 * time.Second} }

// do sends r and decodes the JSON answer into out.
func (t transport) do(ctx context.Context, r request, out any) error {
	retries := t.retries
	if r.once {
		retries = 0
	}
	for attempt := 0; ; attempt++ {
		wait, err := t.try(ctx, r, out)
		if err == nil || wait < 0 || attempt >= retries {
			return err
		}
		if wait == 0 {
			wait = time.Duration(float64(250*time.Millisecond) * float64(int(1)<<attempt) * (1 + rand.Float64()))
		}
		timer := time.NewTimer(wait)
		select {
		case <-ctx.Done():
			timer.Stop()
			return ctx.Err()
		case <-timer.C:
		}
	}
}

// try sends r once. The wait is negative when another try is no use, and 0 for the usual backoff.
func (t transport) try(ctx context.Context, r request, out any) (time.Duration, error) {
	req, err := http.NewRequestWithContext(ctx, r.method, r.url, bytes.NewReader(r.body))
	if err != nil {
		return -1, err
	}
	req.Header.Set("Accept", "application/json")
	req.Header.Set("User-Agent", "glot-sdk-go/"+Version)
	for k, v := range r.header {
		req.Header.Set(k, v)
	}
	res, err := t.client.Do(req)
	if err != nil {
		var timeout interface{ Timeout() bool }
		if ctx.Err() != nil || (errors.As(err, &timeout) && timeout.Timeout()) {
			return -1, err
		}
		return 0, err
	}
	defer res.Body.Close()
	body, err := io.ReadAll(io.LimitReader(res.Body, maxBody))
	if err != nil {
		return 0, err
	}
	if res.StatusCode >= 200 && res.StatusCode < 300 {
		if err := json.Unmarshal(body, out); err != nil {
			return -1, fmt.Errorf("tradeglot: unexpected answer from %s: %w", req.URL.Host, err)
		}
		return -1, nil
	}
	e, stated := errorOf(res, body)
	switch res.StatusCode {
	case http.StatusTooManyRequests, http.StatusBadGateway, http.StatusServiceUnavailable, http.StatusGatewayTimeout:
		if e.RetryAfter > maxWait {
			return -1, e
		}
		if stated {
			return max(e.RetryAfter, time.Millisecond), e
		}
		return 0, e
	}
	return -1, e
}

// errorOf reads the error shapes the API uses: {error}, OAuth's description, and problem+json.
// The second result says whether the API gave a Retry-After.
func errorOf(res *http.Response, body []byte) (*APIError, bool) {
	var b map[string]any
	_ = json.Unmarshal(body, &b) // an error page is not JSON; the status still tells
	first := func(fallback string, keys ...string) string {
		for _, k := range keys {
			if s, ok := b[k].(string); ok && s != "" {
				return s
			}
		}
		return fallback
	}
	e := &APIError{
		Status:  res.StatusCode,
		Code:    first(fmt.Sprintf("http_%d", res.StatusCode), "code", "error"),
		Message: first(res.Status, "error_description", "message", "detail", "error"),
	}
	s, err := strconv.ParseUint(res.Header.Get("Retry-After"), 10, 31)
	e.RetryAfter = time.Duration(s) * time.Second
	return e, err == nil
}
