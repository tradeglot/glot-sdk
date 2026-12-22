import { ApiError, AuthError, TradeGlotError } from "./errors.ts";

export const VERSION = "0.1.0";

export interface HttpOptions {
  /** Your own fetch, for tests or proxies. */
  fetch?: typeof fetch;
  /** Extra tries after 429, 502, 503, 504 or a lost connection. Default 2. */
  maxRetries?: number;
  /** Time limit of one try. Default 30,000. */
  timeoutMs?: number;
}

/** A longer `Retry-After` is reported to the caller instead of slept through. */
const MAX_WAIT_S = 10;
const RETRY = new Set([429, 502, 503, 504]);
const inNode = typeof process !== "undefined" && Boolean(process.versions?.node);

export class Http {
  readonly #options: HttpOptions;

  constructor(options: HttpOptions) {
    this.#options = options;
  }

  /** Sends a request and returns the JSON body. `once` turns retries off. */
  async json(url: string, init: RequestInit = {}, once = false): Promise<unknown> {
    const send = this.#options.fetch ?? fetch;
    const tries = once ? 0 : (this.#options.maxRetries ?? 2);
    const headers = new Headers(init.headers);
    headers.set("accept", "application/json");
    // Browsers set their own, and TradeGlot's CORS rules allow no extra header.
    if (inNode) headers.set("user-agent", `glot-sdk-js/${VERSION}`);
    for (let attempt = 0; ; attempt++) {
      let res: Response;
      try {
        const signal = AbortSignal.timeout(this.#options.timeoutMs ?? 30_000);
        res = await send(url, { ...init, headers, signal, redirect: "error" });
      } catch (cause) {
        const timedOut = cause instanceof Error && cause.name === "TimeoutError";
        if (!timedOut && attempt < tries) {
          await sleep(backoff(attempt));
          continue;
        }
        throw new TradeGlotError(`${new URL(url).host} ${timedOut ? "did not answer in time" : "could not be reached"}`, { cause });
      }
      if (res.ok) {
        try {
          return await res.json();
        } catch (cause) {
          throw new TradeGlotError(`${new URL(url).host} sent an answer that is not JSON`, { cause });
        }
      }
      const retryAfter = seconds(res.headers.get("retry-after"));
      if (RETRY.has(res.status) && attempt < tries && (retryAfter ?? 0) <= MAX_WAIT_S) {
        await res.body?.cancel();
        await sleep(retryAfter === null ? backoff(attempt) : retryAfter * 1000);
        continue;
      }
      throw await errorOf(res, retryAfter);
    }
  }
}

/** Reads the error shapes the API uses: `{ error }`, OAuth's description, and problem+json. */
async function errorOf(res: Response, retryAfter: number | null): Promise<ApiError> {
  const body = (await res.json().catch(() => null)) as Record<string, unknown> | null;
  const text = (key: string) => (typeof body?.[key] === "string" ? (body[key] as string) : undefined);
  const code = text("code") ?? text("error") ?? `http_${res.status}`;
  const message = text("error_description") ?? text("message") ?? text("detail") ?? text("error") ?? `HTTP ${res.status}`;
  return res.status === 401 ? new AuthError(401, code, message) : new ApiError(res.status, code, message, retryAfter);
}

const sleep = (ms: number) => new Promise((done) => setTimeout(done, ms));
const backoff = (attempt: number) => 250 * 2 ** attempt * (1 + Math.random());
const seconds = (v: string | null) => (v !== null && /^\d+$/.test(v) ? Number(v) : null);
