// Signs in through the browser, keeps the tokens in a file, and prints recent candles.
//   node examples/sign-in.ts
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { finishSignIn, registerApp, Session, startSignIn, TradeGlot, type Tokens } from "../src/index.ts";

const FILE = ".tradeglot-session.json"; // holds secrets: keep it out of version control
const redirectUri = "http://127.0.0.1:8765/callback";
const saved: { clientId?: string; tokens?: Tokens } = existsSync(FILE) ? JSON.parse(readFileSync(FILE, "utf8")) : {};
const save = () => writeFileSync(FILE, JSON.stringify(saved), { mode: 0o600 });

saved.clientId ??= (await registerApp({ name: "SDK example", redirectUris: [redirectUri] })).client_id;
save();
const clientId = saved.clientId;

if (!saved.tokens) {
  const start = await startSignIn({ clientId, redirectUri, scopes: ["code", "market:read"] });
  console.log(`Open this address and allow access:\n\n${start.url}\n`);
  const callbackUrl = await new Promise<string>((done) => {
    const server = createServer((req, res) => {
      if (!req.url?.startsWith("/callback")) return void res.writeHead(404).end();
      res.end("You can close this tab.", () => server.close());
      done(`http://127.0.0.1:8765${req.url}`);
    }).listen(8765, "127.0.0.1");
  });
  saved.tokens = await finishSignIn({ clientId, redirectUri, callbackUrl, ...start });
  save();
}

const session = new Session({ clientId, tokens: saved.tokens, onTokens: (tokens) => ((saved.tokens = tokens), save()) });
const tradeglot = new TradeGlot({ auth: session });
const { candles, status, source } = await tradeglot.market.candles("XAUUSD", { timeframe: "H1", limit: 5 });
console.log(`${source}, ${status}. Not a broker quote.`);
console.table(candles);
