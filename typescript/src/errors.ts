/** Base of every error this SDK throws on purpose. */
export class TradeGlotError extends Error {
  override name = "TradeGlotError";
}

/** The API refused a request. */
export class ApiError extends TradeGlotError {
  override name = "ApiError";
  /** HTTP status; 200 for an error inside a JSON-RPC reply. */
  readonly status: number;
  /** The API's own error code, for example `sign_in_required`, or the JSON-RPC code as text. */
  readonly code: string;
  /** Seconds to wait before trying again, when the API said so. */
  readonly retryAfter: number | null;

  constructor(status: number, code: string, message: string, retryAfter: number | null = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.retryAfter = retryAfter;
  }
}

/** Sign-in is missing, expired or was revoked: the person has to sign in again. */
export class AuthError extends ApiError {
  override name = "AuthError";
}

/** A tool ran and could not answer, for example an unknown symbol. The message is written for people. */
export class ToolError extends TradeGlotError {
  override name = "ToolError";
  readonly tool: string;

  constructor(tool: string, message: string) {
    super(message);
    this.tool = tool;
  }
}
