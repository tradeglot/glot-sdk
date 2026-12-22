package tradeglot

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"strconv"
	"strings"
	"time"
)

const webhookTolerance = 5 * time.Minute

// VerifyWebhook checks the TradeGlot-Signature header over the raw body and returns the event. Pass
// both secrets while you rotate. Then ignore ids you have already seen.
//
// It follows the TGS-6 draft; TradeGlot does not send webhooks yet.
func VerifyWebhook(rawBody []byte, signature string, secrets ...string) (*WebhookEvent, error) {
	return verifyWebhook(rawBody, signature, time.Now(), secrets)
}

func verifyWebhook(rawBody []byte, signature string, now time.Time, secrets []string) (*WebhookEvent, error) {
	var stamp string
	var given [][]byte
	for _, part := range strings.Split(signature, ",") {
		key, value, _ := strings.Cut(strings.TrimSpace(part), "=")
		switch key {
		case "t":
			stamp = value
		case "v1":
			if mac, err := hex.DecodeString(value); err == nil {
				given = append(given, mac)
			}
		}
	}
	seconds, err := strconv.ParseInt(stamp, 10, 64)
	if err != nil || seconds < now.Add(-webhookTolerance).Unix() || seconds > now.Add(webhookTolerance).Unix() {
		return nil, errors.New("tradeglot: webhook time is missing or more than 5 minutes off")
	}
	for _, secret := range secrets {
		if secret == "" {
			return nil, errors.New("tradeglot: webhook secret is empty")
		}
		mac := hmac.New(sha256.New, []byte(secret))
		mac.Write([]byte(stamp + "."))
		mac.Write(rawBody)
		sum := mac.Sum(nil)
		for _, g := range given {
			if hmac.Equal(sum, g) {
				event := new(WebhookEvent)
				return result(event, json.Unmarshal(rawBody, event))
			}
		}
	}
	return nil, errors.New("tradeglot: webhook signature does not match")
}
