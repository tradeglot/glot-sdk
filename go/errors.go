package tradeglot

import (
	"errors"
	"fmt"
	"net/http"
	"time"
)

// APIError means the API refused a request.
type APIError struct {
	// Status is the HTTP status; 200 for an error inside a JSON-RPC reply.
	Status int
	// Code is the API's own error code, for example "sign_in_required", or the JSON-RPC code.
	Code string
	// Message explains the error.
	Message string
	// RetryAfter is how long to wait before trying again, or 0 when the API did not say.
	RetryAfter time.Duration
}

func (e *APIError) Error() string { return fmt.Sprintf("tradeglot: %s (%s)", e.Message, e.Code) }

// ToolError means a tool ran and could not answer, for example an unknown symbol. The message is
// written for people.
type ToolError struct {
	Tool    string
	Message string
}

func (e *ToolError) Error() string { return "tradeglot: " + e.Message }

// NeedsSignIn reports whether the person has to sign in again: the sign-in is missing, expired or revoked.
func NeedsSignIn(err error) bool {
	var e *APIError
	return errors.As(err, &e) && (e.Status == http.StatusUnauthorized || e.Code == "invalid_grant" || e.Code == "access_denied")
}
