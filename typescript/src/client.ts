import { ID_URL, Session } from "./auth.ts";
import { ApiError, AuthError, ToolError, TradeGlotError } from "./errors.ts";
import type * as t from "./generated/types.ts";
import { Http, type HttpOptions } from "./http.ts";

export interface ClientOptions extends HttpOptions {
  /** A `Session`, or an API token from the person's account (Glot code tools only). */
  auth?: Session | string;
  hubUrl?: string;
  idUrl?: string;
  /** Host of the parts that need no account. */
  publicUrl?: string;
}

export type Timeframe = "M1" | "M5" | "M15" | "M30" | "H1" | "H4" | "D1";
export type Impact = "low" | "medium" | "high";

export interface Tool {
  name: string;
  title?: string;
  description?: string;
  inputSchema: Record<string, unknown>;
}

interface Reply {
  result?: { structuredContent?: unknown; content?: { type: string; text?: string }[]; isError?: boolean; tools?: Tool[] };
  error?: { code: number; message: string };
}

const PROTOCOL = "2026-07-28";
const trim = (url: string) => url.replace(/\/+$/, "");
const query = (values: Record<string, string | number | undefined>) => {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(values)) if (v !== undefined) q.set(k, String(v));
  return q.size ? `?${q}` : "";
};
const day = (v: string | Date | undefined) => (v instanceof Date ? v.toISOString() : v);

/**
 * The TradeGlot client. Without `auth` it reaches the Glot code tools, the calendar and the script
 * library. Nothing in it places, changes or cancels an order, or moves funds.
 */
export class TradeGlot {
  readonly #http: Http;
  readonly #auth: Session | string | undefined;
  readonly #hub: string;
  readonly #id: string;
  readonly #public: string;
  #calls = 0;

  constructor(options: ClientOptions = {}) {
    this.#http = new Http(options);
    this.#auth = options.auth;
    this.#hub = trim(options.hubUrl ?? "https://mcp.tradeglot.com");
    this.#id = trim(options.idUrl ?? ID_URL);
    this.#public = trim(options.publicUrl ?? "https://studio-preview.tradeglot.com");
  }

  /** Glot code tools. They work without an account, with a lower limit. */
  readonly glot = {
    /** Checks Glot source: findings with `GLT-` codes, and the portability score of a strategy. */
    check: (source: string) => this.#glot<t.CheckResult>("compile_check", { source }),
    /** Converts Pine Script v4, v5 or v6 to Glot, with a report. Read `items` before you use the result. */
    convertPine: (source: string) => this.#glot<t.Conversion>("convert_code", { source, from: "pine" }),
    /** Runs the `test` blocks of Glot source, all or one by name. */
    runTests: (source: string, name?: string) => this.#glot<t.TestRun>("run_tests", { source, name }),
  };

  /** TradeGlot reference prices (scope `market:read`). Not broker quotes, not advice. */
  readonly market = {
    symbols: async () => (await this.#tool<t.SymbolList>("market_list_symbols")).symbols,
    quote: (symbol: string) => this.#tool<t.Quote>("market_get_quote", { symbol }),
    /** Up to 500 candles, oldest first. Defaults: H1, 100 candles. */
    candles: (symbol: string, options: { timeframe?: Timeframe; limit?: number } = {}) =>
      this.#tool<t.CandleSeries>("market_get_candles", { symbol, ...options }),
  };

  /** The person's money rules (scope `market:read`). */
  readonly risk = {
    /** Checks a draft order. It only checks: nothing is sent. */
    checkOrder: (draft: t.OrderDraft) => this.#tool<t.OrderCheck>("risk_check_order", { ...draft }),
  };

  /** The person's connected accounts, read only (scope `account:read`). */
  readonly account = {
    connections: () => this.#tool<t.ConnectionList>("account_list_connections"),
    balances: (venue: string) => this.#tool<t.BalanceList>("account_get_balances", { venue }),
    /** Linked MetaTrader 5 terminals with their open positions. */
    positions: async () => (await this.#tool<t.PositionList>("account_get_positions")).accounts,
  };

  /** Economic calendar: official release dates. No account needed. */
  readonly calendar = {
    /** Default range: yesterday to 14 days ahead; at most 100 days. `impact` is the lowest to include. */
    get: (options: { from?: string | Date; to?: string | Date; currencies?: string[]; impact?: Impact } = {}) => {
      const { from, to, currencies, impact } = options;
      const q = query({ from: day(from), to: day(to), currencies: currencies?.join(","), impact });
      return this.#http.json(`${this.#public}/api/feed/v1/calendar${q}`) as Promise<t.Calendar>;
    },
  };

  /** The community script library. No account needed. */
  readonly scripts = {
    /** One page of up to 30 scripts; `page` starts at 0. */
    list: (options: { q?: string; kind?: string; sort?: "new" | "name" | "used"; page?: number } = {}) =>
      this.#http.json(`${this.#id}/scripts${query(options)}`) as Promise<t.ScriptPage>,
    /** Every matching script, page after page. */
    all: (options: { q?: string; kind?: string; sort?: "new" | "name" | "used" } = {}) => this.#allScripts(options),
    get: async (owner: string, slug: string) =>
      ((await this.#http.json(this.#script(owner, slug))) as { script: t.ScriptDetail }).script,
    /** Source of an open script. Keep its license and author when you use it. */
    source: (owner: string, slug: string, version?: number) =>
      this.#http.json(`${this.#script(owner, slug)}/source${query({ version })}`) as Promise<t.ScriptSource>,
  };

  /** The hosted tools as they are, for tools this SDK has no method for yet. */
  readonly tools = {
    list: async (): Promise<Tool[]> => (await this.#hosted("tools/list", {})).result?.tools ?? [],
    /** Calls a tool by its full name and returns its data as the server sent it. */
    call: (name: string, args: Record<string, unknown> = {}) => this.#tool<unknown>(name, args),
  };

  async *#allScripts(options: object): AsyncGenerator<t.Script> {
    for (let page = 0; ; page++) {
      const { scripts, more } = await this.scripts.list({ ...options, page });
      yield* scripts;
      if (!more || !scripts.length) return;
    }
  }

  #script(owner: string, slug: string): string {
    return `${this.#id}/scripts/${encodeURIComponent(owner)}/${encodeURIComponent(slug)}`;
  }

  async #glot<T>(name: string, args: Record<string, unknown>): Promise<T> {
    if (this.#auth) return this.#tool<T>(`glot_${name}`, args);
    return dataOf<T>(name, await this.#rpc(`${this.#public}/api/mcp`, "tools/call", { name, arguments: args }));
  }

  async #tool<T>(name: string, args: Record<string, unknown> = {}): Promise<T> {
    return dataOf<T>(name, await this.#hosted("tools/call", { name, arguments: args }));
  }

  /** A signed-in call; a session whose token was refused gets one refresh and one more try. */
  async #hosted(method: string, params: object): Promise<Reply> {
    const url = `${this.#hub}/mcp`;
    const auth = this.#auth;
    if (!auth) throw new AuthError(401, "sign_in_required", "this call needs `auth`: sign in, or pass an API token");
    if (typeof auth === "string") return this.#rpc(url, method, params, auth);
    const token = await auth.accessToken();
    try {
      return await this.#rpc(url, method, params, token);
    } catch (e) {
      if (!(e instanceof AuthError)) throw e;
      return this.#rpc(url, method, params, await auth.accessToken(token));
    }
  }

  // Every tool this SDK knows only reads, so a lost answer is safe to ask for again; an unknown one is not retried.
  async #rpc(url: string, method: string, params: object, token?: string): Promise<Reply> {
    const headers: Record<string, string> = { "content-type": "application/json", "mcp-protocol-version": PROTOCOL };
    if (token) headers.authorization = `Bearer ${token}`;
    const body = JSON.stringify({ jsonrpc: "2.0", id: ++this.#calls, method, params });
    const name = (params as { name?: string }).name ?? "";
    return (await this.#http.json(url, { method: "POST", headers, body }, !READS.test(name))) as Reply;
  }
}

const READS = /^$|^(glot_)?(compile_check|convert_code|run_tests)$|^market_|^risk_check_order$|^account_(list|get)_/;

function dataOf<T>(tool: string, reply: Reply): T {
  if (reply.error) {
    const { code, message } = reply.error;
    const hint = /^unknown tool/.test(message) ? "; the sign-in may lack the scope this tool needs" : "";
    throw new ApiError(200, String(code), message + hint);
  }
  const result = reply.result;
  const text = result?.content?.find((c) => c.type === "text")?.text ?? "";
  if (result?.isError) throw new ToolError(tool, text || "the tool failed");
  if (result?.structuredContent === undefined) throw new TradeGlotError(`${tool} sent an answer without data`);
  return result.structuredContent as T;
}
