package tradeglot

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math/big"
	"regexp"
)

// Decimal is an exact decimal number kept as text, for example "4116.40". Use Rat for arithmetic,
// or hand its text to the decimal package you already use. It never passes through a float.
type Decimal string

var decimalText = regexp.MustCompile(`^-?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]{1,3})?$`)

// Rat returns the exact value.
func (d Decimal) Rat() (*big.Rat, error) {
	if !decimalText.MatchString(string(d)) {
		return nil, fmt.Errorf("tradeglot: %q is not a decimal number", string(d))
	}
	r, ok := new(big.Rat).SetString(string(d))
	if !ok {
		return nil, fmt.Errorf("tradeglot: %q is not a decimal number", string(d))
	}
	return r, nil
}

// MarshalJSON writes the number as a JSON string.
func (d Decimal) MarshalJSON() ([]byte, error) {
	if !decimalText.MatchString(string(d)) {
		return nil, fmt.Errorf("tradeglot: %q is not a decimal number", string(d))
	}
	return json.Marshal(string(d))
}

// UnmarshalJSON reads a JSON string or a JSON number, digit for digit.
func (d *Decimal) UnmarshalJSON(b []byte) error {
	if bytes.Equal(b, []byte("null")) {
		return nil
	}
	text := string(b)
	if b[0] == '"' {
		if err := json.Unmarshal(b, &text); err != nil {
			return err
		}
	}
	if !decimalText.MatchString(text) {
		return fmt.Errorf("tradeglot: %q is not a decimal number", text)
	}
	*d = Decimal(text)
	return nil
}

// Ptr returns a pointer to v, for the optional fields of a request.
func Ptr[T any](v T) *T { return &v }
