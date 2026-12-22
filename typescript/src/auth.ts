import { AuthError, ApiError, TradeGlotError } from "./errors.ts";
import type { ClientRegistration, TokenResponse } from "./generated/types.ts";
import { Http, type HttpOptions } from "./http.ts";

export const ID_URL = "https://id.tradeglot.com";

/**
 * `code`: Glot tools. `market:read`: prices and money-rule checks. `account:read`: balances and
 * positions of the venues the person connected, read only. No scope can place orders or move funds.
 */
export type Scope = "code" | "market:read" | "account:read";

export interface Tokens {
  accessToken: string;
  refreshToken: string;
  /** Unix time in milliseconds. */
  expiresAt: number;
  scope: string;
}

export interface AuthOptions extends HttpOptions {
  idUrl?: string;
}

const idUrl = (o: AuthOptions) => (o.idUrl ?? ID_URL).replace(/\/+$/, "");
const base64url = (bytes: Uint8Array) =>
  btoa(String.fromCharCode(...bytes)).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
const random = () => base64url(crypto.getRandomValues(new Uint8Array(32)));

/** Registers your app once. Store the returned `client_id` and reuse it on every start. */
export async function registerApp(app: { name: string; redirectUris: string[] }, options: AuthOptions = {}): Promise<ClientRegistration> {
  const body = JSON.stringify({ client_name: app.name, redirect_uris: app.redirectUris, token_endpoint_auth_method: "none" });
  const init = { method: "POST", headers: { "content-type": "application/json" }, body };
  return (await new Http(options).json(`${idUrl(options)}/oauth/register`, init, true)) as ClientRegistration;
}

export interface SignIn {
  /** Open this in the person's browser. */
  url: string;
  /** Keep both until the person comes back, then pass them to `finishSignIn`. */
  state: string;
  codeVerifier: string;
}

/** Starts a sign-in (OAuth 2.1 with PKCE). */
export async function startSignIn(
  app: { clientId: string; redirectUri: string; scopes?: Scope[] },
  options: AuthOptions = {},
): Promise<SignIn> {
  const [state, codeVerifier] = [random(), random()];
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(codeVerifier));
  const query = new URLSearchParams({
    response_type: "code",
    client_id: app.clientId,
    redirect_uri: app.redirectUri,
    scope: (app.scopes ?? ["code", "market:read"]).join(" "),
    state,
    code_challenge: base64url(new Uint8Array(digest)),
    code_challenge_method: "S256",
  });
  return { url: `${idUrl(options)}/oauth/authorize?${query}`, state, codeVerifier };
}

/** Turns the address the person was sent back to into tokens. Checks `state` and the issuer. */
export async function finishSignIn(
  app: { clientId: string; redirectUri: string; callbackUrl: string; state: string; codeVerifier: string },
  options: AuthOptions = {},
): Promise<Tokens> {
  const back = new URL(app.callbackUrl).searchParams;
  if (back.get("state") !== app.state) throw new TradeGlotError("the sign-in answer does not belong to this request (state differs)");
  const error = back.get("error");
  if (error) throw new AuthError(400, error, error === "access_denied" ? "the person did not allow access" : `sign-in failed: ${error}`);
  const issuer = back.get("iss");
  if (issuer !== null && issuer !== idUrl(options)) throw new TradeGlotError("the sign-in answer comes from another server");
  const form = {
    grant_type: "authorization_code",
    client_id: app.clientId,
    redirect_uri: app.redirectUri,
    code: back.get("code") ?? "",
    code_verifier: app.codeVerifier,
  };
  return tokenRequest(form, options);
}

async function tokenRequest(form: Record<string, string>, options: AuthOptions): Promise<Tokens> {
  try {
    // Never retried: a code works once, and a refresh token sent twice ends the whole grant.
    const init = { method: "POST", body: new URLSearchParams(form) };
    const t = (await new Http(options).json(`${idUrl(options)}/oauth/token`, init, true)) as TokenResponse;
    return { accessToken: t.access_token, refreshToken: t.refresh_token, expiresAt: Date.now() + t.expires_in * 1000, scope: t.scope };
  } catch (e) {
    if (e instanceof ApiError && e.code === "invalid_grant") throw new AuthError(e.status, e.code, e.message);
    throw e;
  }
}

/**
 * A signed-in person. Refreshes the access token when needed. Use one Session per grant: each
 * refresh replaces the refresh token, and two copies refreshing on their own end the grant.
 */
export class Session {
  readonly clientId: string;
  #tokens: Tokens;
  readonly #save: ((tokens: Tokens) => void | Promise<void>) | undefined;
  readonly #options: AuthOptions;
  #refreshing: Promise<string> | null = null;

  /** `onTokens` runs after every refresh, before the new token is used: store the tokens there. */
  constructor(session: { clientId: string; tokens: Tokens; onTokens?: (tokens: Tokens) => void | Promise<void> }, options: AuthOptions = {}) {
    this.clientId = session.clientId;
    this.#tokens = session.tokens;
    this.#save = session.onTokens;
    this.#options = options;
  }

  get tokens(): Tokens {
    return this.#tokens;
  }

  /** A token that is good for at least another minute. `rejected`: a token the API just refused. */
  async accessToken(rejected?: string): Promise<string> {
    const { accessToken, expiresAt } = this.#tokens;
    if (accessToken !== rejected && Date.now() < expiresAt - 60_000) return accessToken;
    this.#refreshing ??= this.#refresh().finally(() => (this.#refreshing = null));
    return this.#refreshing;
  }

  async #refresh(): Promise<string> {
    const form = { grant_type: "refresh_token", client_id: this.clientId, refresh_token: this.#tokens.refreshToken };
    this.#tokens = await tokenRequest(form, this.#options);
    await this.#save?.(this.#tokens);
    return this.#tokens.accessToken;
  }

  /** Signs out: the access and refresh tokens stop working. */
  async revoke(): Promise<void> {
    const init = { method: "POST", body: new URLSearchParams({ token: this.#tokens.refreshToken }) };
    await new Http(this.#options).json(`${idUrl(this.#options)}/oauth/revoke`, init);
  }
}
