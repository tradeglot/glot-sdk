// Signs in through the browser, keeps the tokens in a file, and prints recent candles.
//
//	go run ./examples/signin
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"net/url"
	"os"

	tradeglot "github.com/tradeglot/glot-sdk/go"
)

const file = ".tradeglot-session.json" // holds secrets: keep it out of version control

type saved struct {
	ClientID string            `json:"client_id"`
	Tokens   *tradeglot.Tokens `json:"tokens,omitempty"`
}

func (s saved) write() error {
	text, err := json.Marshal(s)
	if err != nil {
		return err
	}
	return os.WriteFile(file, text, 0o600)
}

func main() {
	if err := run(context.Background()); err != nil {
		log.Fatal(err)
	}
}

func run(ctx context.Context) error {
	var s saved
	if text, err := os.ReadFile(file); err == nil {
		if err := json.Unmarshal(text, &s); err != nil {
			return err
		}
	}
	app := tradeglot.App{ClientID: s.ClientID, RedirectURI: "http://127.0.0.1:8765/callback"}
	if app.ClientID == "" {
		if err := app.Register(ctx, "SDK example"); err != nil {
			return err
		}
		s.ClientID = app.ClientID
		if err := s.write(); err != nil {
			return err
		}
	}
	if s.Tokens == nil {
		start, err := app.StartSignIn()
		if err != nil {
			return err
		}
		fmt.Printf("Open this address and allow access:\n\n%s\n\n", start.URL)
		callback, err := waitForBrowser()
		if err != nil {
			return err
		}
		if s.Tokens, err = app.FinishSignIn(ctx, start, callback); err != nil {
			return err
		}
		if err := s.write(); err != nil {
			return err
		}
	}
	session := tradeglot.NewSession(app, *s.Tokens, func(t tradeglot.Tokens) error {
		s.Tokens = &t
		return s.write()
	})
	client := tradeglot.New(tradeglot.WithSession(session))
	series, err := client.MarketCandles(ctx, "XAUUSD", tradeglot.CandleOptions{Timeframe: "H1", Limit: 5})
	if err != nil {
		return err
	}
	fmt.Printf("%s, %s. Not a broker quote.\n", series.Source, series.Status)
	for _, c := range series.Candles {
		fmt.Println(c.Time.Format("2006-01-02 15:04"), "UTC", c.Open, c.High, c.Low, c.Close)
	}
	return nil
}

// waitForBrowser serves the redirect address until the browser comes back.
func waitForBrowser() (url.Values, error) {
	back := make(chan url.Values, 1)
	mux := http.NewServeMux()
	mux.HandleFunc("/callback", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, "You can close this tab.")
		select {
		case back <- r.URL.Query():
		default:
		}
	})
	server := &http.Server{Addr: "127.0.0.1:8765", Handler: mux}
	failed := make(chan error, 1)
	go func() { failed <- server.ListenAndServe() }()
	select {
	case q := <-back:
		return q, server.Shutdown(context.Background())
	case err := <-failed:
		return nil, err
	}
}
