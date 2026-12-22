package tradeglot

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/base64"
	"encoding/json"
	"errors"
	"net/http"
	"net/url"
	"strings"
	"sync"
	"time"
)

// Scopes an app can ask for. No scope can place orders or move funds.
const (
	ScopeCode        = "code"         // Glot code tools
	ScopeMarketRead  = "market:read"  // prices and money-rule checks
	ScopeAccountRead = "account:read" // balances and positions of connected venues, read only
)

const defaultIDURL = "https://id.tradeglot.com"

// App is your registered app. Register it once and store ClientID.
type App struct {
	ClientID    string
	RedirectURI string
	// Scopes to ask for; empty means code and market:read.
	Scopes []string
	// IDURL and HTTPClient are for tests and proxies.
	IDURL      string
	HTTPClient *http.Client
}

// Tokens of a signed-in person. They are secrets; store them safely.
type Tokens struct {
	AccessToken  string    `json:"access_token"`
	RefreshToken string    `json:"refresh_token"`
	ExpiresAt    time.Time `json:"expires_at"`
	Scope        string    `json:"scope"`
}

// SignIn is a started sign-in. Open URL in the person's browser; keep the rest until they come back.
type SignIn struct {
	URL, State, CodeVerifier string
}

func (a *App) idURL() string {
	if a.IDURL != "" {
		return strings.TrimRight(a.IDURL, "/")
	}
	return defaultIDURL
}

func (a *App) http() transport {
	if a.HTTPClient != nil {
		return transport{client: a.HTTPClient, retries: 2}
	}
	return transport{client: defaultHTTPClient(), retries: 2}
}

// Register registers the app under name with its RedirectURI and fills in ClientID.
func (a *App) Register(ctx context.Context, name string) error {
	body, err := json.Marshal(map[string]any{
		"client_name": name, "redirect_uris": []string{a.RedirectURI}, "token_endpoint_auth_method": "none",
	})
	if err != nil {
		return err
	}
	var out ClientRegistration
	r := request{method: "POST", url: a.idURL() + "/oauth/register", body: body, once: true, header: map[string]string{"Content-Type": "application/json"}}
	if err := a.http().do(ctx, r, &out); err != nil {
		return err
	}
	a.ClientID = out.ClientID
	return nil
}

// StartSignIn starts a sign-in (OAuth 2.1 with PKCE).
func (a *App) StartSignIn() (*SignIn, error) {
	state, err := randomText()
	if err != nil {
		return nil, err
	}
	verifier, err := randomText()
	if err != nil {
		return nil, err
	}
	scopes := a.Scopes
	if len(scopes) == 0 {
		scopes = []string{ScopeCode, ScopeMarketRead}
	}
	sum := sha256.Sum256([]byte(verifier))
	q := url.Values{
		"response_type": {"code"}, "client_id": {a.ClientID}, "redirect_uri": {a.RedirectURI},
		"scope": {strings.Join(scopes, " ")}, "state": {state},
		"code_challenge": {base64.RawURLEncoding.EncodeToString(sum[:])}, "code_challenge_method": {"S256"},
	}
	return &SignIn{URL: a.idURL() + "/oauth/authorize?" + q.Encode(), State: state, CodeVerifier: verifier}, nil
}

// FinishSignIn turns the query of the address the person was sent back to into tokens. It checks
// the state and the issuer.
func (a *App) FinishSignIn(ctx context.Context, s *SignIn, callback url.Values) (*Tokens, error) {
	if s.State == "" || subtle.ConstantTimeCompare([]byte(callback.Get("state")), []byte(s.State)) != 1 {
		return nil, errors.New("tradeglot: the sign-in answer does not belong to this request (state differs)")
	}
	if code := callback.Get("error"); code != "" {
		message := "sign-in failed"
		if code == "access_denied" {
			message = "the person did not allow access"
		}
		return nil, &APIError{Status: http.StatusBadRequest, Code: code, Message: message}
	}
	if callback.Has("iss") && callback.Get("iss") != a.idURL() {
		return nil, errors.New("tradeglot: the sign-in answer comes from another server")
	}
	return a.token(ctx, url.Values{
		"grant_type": {"authorization_code"}, "client_id": {a.ClientID}, "redirect_uri": {a.RedirectURI},
		"code": {callback.Get("code")}, "code_verifier": {s.CodeVerifier},
	})
}

func (a *App) token(ctx context.Context, form url.Values) (*Tokens, error) {
	var t TokenResponse
	// Never retried: a code works once, and a refresh token sent twice ends the whole grant.
	if err := a.http().do(ctx, a.form("/oauth/token", form, true), &t); err != nil {
		return nil, err
	}
	return &Tokens{
		AccessToken: t.AccessToken, RefreshToken: t.RefreshToken, Scope: t.Scope,
		ExpiresAt: time.Now().Add(time.Duration(t.ExpiresIn) * time.Second),
	}, nil
}

func (a *App) form(path string, form url.Values, once bool) request {
	return request{
		method: "POST", url: a.idURL() + path, body: []byte(form.Encode()), once: once,
		header: map[string]string{"Content-Type": "application/x-www-form-urlencoded"},
	}
}

// Session is a signed-in person; it refreshes the access token when needed and is safe for
// concurrent use. Use one Session per grant: each refresh replaces the refresh token, and two
// copies refreshing on their own end the grant.
type Session struct {
	app    App
	save   func(Tokens) error
	mu     sync.Mutex
	tokens Tokens
}

// NewSession returns a session. save runs after every refresh, before the new token is used:
// store the tokens there. It may be nil.
func NewSession(app App, tokens Tokens, save func(Tokens) error) *Session {
	return &Session{app: app, tokens: tokens, save: save}
}

// accessToken returns a token good for at least another minute. rejected is one the API just refused.
func (s *Session) accessToken(ctx context.Context, rejected string) (string, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.tokens.AccessToken != rejected && time.Until(s.tokens.ExpiresAt) > time.Minute {
		return s.tokens.AccessToken, nil
	}
	// The caller giving up must not lose the new refresh token on its way here.
	t, err := s.app.token(context.WithoutCancel(ctx), url.Values{
		"grant_type": {"refresh_token"}, "client_id": {s.app.ClientID}, "refresh_token": {s.tokens.RefreshToken},
	})
	if err != nil {
		return "", err
	}
	s.tokens = *t
	if s.save != nil {
		if err := s.save(*t); err != nil {
			return "", err
		}
	}
	return t.AccessToken, nil
}

// Revoke signs out: the access and refresh tokens stop working.
func (s *Session) Revoke(ctx context.Context) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	var out struct{}
	return s.app.http().do(ctx, s.app.form("/oauth/revoke", url.Values{"token": {s.tokens.RefreshToken}}, false), &out)
}

func randomText() (string, error) {
	b := make([]byte, 32)
	if _, err := rand.Read(b); err != nil {
		return "", err
	}
	return base64.RawURLEncoding.EncodeToString(b), nil
}
