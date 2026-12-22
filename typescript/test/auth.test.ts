import assert from "node:assert/strict";
import { createHash, createHmac } from "node:crypto";
import { test } from "node:test";
import { AuthError, finishSignIn, registerApp, startSignIn, verifyWebhook } from "../src/index.ts";
import { example, mock } from "./mock.ts";

const idUrl = await mock();
const redirectUri = "http://127.0.0.1:8765/callback";

test("sign-in: register, authorize address, code to tokens", async () => {
  const app = await registerApp({ name: "My tool", redirectUris: [redirectUri] }, { idUrl });
  const start = await startSignIn({ clientId: app.client_id, redirectUri, scopes: ["code", "account:read"] }, { idUrl });
  const q = new URL(start.url).searchParams;
  assert.equal(q.get("scope"), "code account:read");
  assert.equal(q.get("code_challenge"), createHash("sha256").update(start.codeVerifier).digest("base64url"));
  const back = { clientId: app.client_id, redirectUri, state: start.state, codeVerifier: start.codeVerifier };
  const callback = (extra: string) => `${redirectUri}?state=${start.state}&${extra}`;
  const tokens = await finishSignIn({ ...back, callbackUrl: callback(`code=test-code&iss=${encodeURIComponent(idUrl)}`) }, { idUrl });
  assert.equal(tokens.accessToken, "test-token");
  assert.ok(tokens.expiresAt > Date.now() + 3_500_000);
  await assert.rejects(finishSignIn({ ...back, callbackUrl: callback("error=access_denied") }, { idUrl }), AuthError);
  await assert.rejects(finishSignIn({ ...back, callbackUrl: callback("code=test-code&iss=https://evil.example") }, { idUrl }), /another server/);
  await assert.rejects(finishSignIn({ ...back, callbackUrl: `${redirectUri}?state=x&code=test-code` }, { idUrl }), /state/);
});

test("webhook signatures", async () => {
  const body = JSON.stringify(example("WebhookEvent"));
  const now = 1_797_496_200_000;
  const sign = (secret: string, t = now / 1000) => `t=${t},v1=${createHmac("sha256", secret).update(`${t}.${body}`).digest("hex")}`;
  assert.deepEqual(await verifyWebhook(body, sign("new"), ["old", "new"], now), example("WebhookEvent"));
  await assert.rejects(verifyWebhook(`${body} `, sign("new"), "new", now), /does not match/);
  await assert.rejects(verifyWebhook(body, sign("other"), "new", now), /does not match/);
  await assert.rejects(verifyWebhook(body, sign("new", now / 1000 - 301), "new", now), /5 minutes/);
  await assert.rejects(verifyWebhook(body, "", "new", now), /5 minutes/);
});
