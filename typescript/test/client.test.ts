import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError, AuthError, Session, ToolError, TradeGlot, TradeGlotError } from "../src/index.ts";
import { example, methods, mock } from "./mock.ts";

const url = await mock();
const at = { hubUrl: url, idUrl: url, publicUrl: url };
const signedIn = new TradeGlot({ ...at, auth: "test-token" });
const anonymous = new TradeGlot(at);

test("every tool of the contract has a method", () => {
  for (const m of methods) {
    const [group, name] = m.split(".") as [keyof TradeGlot, string];
    assert.equal(typeof (signedIn[group] as unknown as Record<string, unknown>)[name], "function", m);
  }
});

test("code tools work with and without sign-in", async () => {
  for (const c of [signedIn, anonymous]) {
    assert.deepEqual(await c.glot.check("glot 0.3"), example("CheckResult"));
    assert.deepEqual(await c.glot.convertPine("//@version=6"), example("Conversion"));
    assert.deepEqual(await c.glot.runTests("glot 0.3", "doubles"), example("TestRun"));
  }
});

test("prices stay text", async () => {
  assert.deepEqual(await signedIn.market.symbols(), example("SymbolList").symbols);
  assert.equal((await signedIn.market.quote("XAUUSD")).price, "4116.40");
  const series = await signedIn.market.candles("XAUUSD", { timeframe: "H1", limit: 2 });
  assert.equal(series.candles[0]?.open, "4116.40");
});

test("risk check and account reads", async () => {
  const check = await signedIn.risk.checkOrder({ symbol: "XAUUSD", side: "BUY", lots: "0.10", entry: "4116.40", sl: "4106.40", equity: "10000", unit: "100", open_orders: 0 });
  assert.equal(check.ok, true);
  assert.deepEqual(await signedIn.account.connections(), example("ConnectionList"));
  assert.deepEqual(await signedIn.account.balances("binance"), example("BalanceList"));
  assert.deepEqual(await signedIn.account.positions(), example("PositionList").accounts);
});

test("calendar and scripts", async () => {
  const calendar = await anonymous.calendar.get({ from: new Date("2026-12-22T00:00:00Z"), currencies: ["USD", "EUR"], impact: "high" });
  assert.deepEqual(calendar, example("Calendar"));
  const calls = (await (await fetch(`${url}/requests`)).json()) as { path: string; query: object; authorization: string | null }[];
  assert.deepEqual(calls.at(-1)?.query, { from: "2026-12-22T00:00:00.000Z", currencies: "USD,EUR", impact: "high" });
  const all = [];
  for await (const s of signedIn.scripts.all({ sort: "new" })) all.push(s);
  assert.equal(all.length, 2, "two pages");
  assert.deepEqual(await anonymous.scripts.get("lan", "ema-ribbon"), example("ScriptDetail"));
  assert.deepEqual(await anonymous.scripts.source("lan", "ema-ribbon", 2), example("ScriptSource"));
  await assert.rejects(anonymous.scripts.source("lan", "hidden"), (e: ApiError) => e.status === 403 && e.code === "code_hidden");
  const sent = (await (await fetch(`${url}/requests`)).json()) as { authorization: string | null }[];
  assert.ok(sent.every((c) => c.authorization === null), "the token goes to the hub only");
});

test("errors", async () => {
  await assert.rejects(signedIn.market.quote("NOPE"), (e: ToolError) => e instanceof ToolError && e.tool === "market_get_quote" && /NOPE/.test(e.message));
  await assert.rejects(anonymous.market.quote("XAUUSD"), AuthError);
  await assert.rejects(new TradeGlot({ ...at, auth: "wrong" }).market.symbols(), AuthError);
  await assert.rejects(signedIn.tools.call("market_nope"), (e: ApiError) => e.code === "-32602" && /scope/.test(e.message));
  await assert.rejects(new TradeGlot({ ...at, publicUrl: "http://127.0.0.1:1", maxRetries: 0 }).calendar.get(), TradeGlotError);
});

test("429 is retried, but a long wait is given back", async () => {
  assert.equal((await signedIn.market.quote("BUSY")).price, "4116.40");
  let calls = 0;
  const busy: typeof fetch = async () => (calls++, new Response('{"error":"busy"}', { status: 429, headers: { "retry-after": "60" } }));
  await assert.rejects(new TradeGlot({ ...at, fetch: busy }).calendar.get(), (e: ApiError) => e.status === 429 && e.retryAfter === 60);
  assert.equal(calls, 1);
});

test("an unknown tool is never sent twice", async () => {
  let calls = 0;
  const down: typeof fetch = async () => (calls++, new Response("{}", { status: 503 }));
  await assert.rejects(new TradeGlot({ ...at, auth: "t", fetch: down }).tools.call("other_do_something"), ApiError);
  assert.equal(calls, 1);
});

test("a session refreshes once for calls made together, and saves the new tokens", async () => {
  const saved: string[] = [];
  const tokens = { accessToken: "old", refreshToken: "test-refresh", expiresAt: Date.now() + 3_600_000, scope: "market:read" };
  const session = new Session({ clientId: "tgc_example", tokens, onTokens: (t) => void saved.push(t.refreshToken) }, { idUrl: url });
  const c = new TradeGlot({ ...at, auth: session });
  const quotes = await Promise.all([c.market.quote("XAUUSD"), c.market.quote("XAUUSD"), c.market.quote("XAUUSD")]);
  assert.equal(quotes.length, 3);
  assert.deepEqual(saved, ["test-refresh-2"]);
  const again = new Session({ clientId: "tgc_example", tokens: { ...tokens, expiresAt: 0 } }, { idUrl: url });
  await assert.rejects(again.accessToken(), AuthError, "a used refresh token means signing in again");
});
