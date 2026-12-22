import { TradeGlotError } from "./errors.ts";
import type { WebhookEvent } from "./generated/types.ts";

/** Oldest and newest timestamp accepted, in seconds from now. */
const TOLERANCE_S = 300;

/**
 * Checks the `TradeGlot-Signature` header over the raw body and returns the event. Throws when the
 * signature or the time is wrong. Pass both secrets while you rotate. Then ignore ids you have seen.
 *
 * Follows the TGS-6 draft; TradeGlot does not send webhooks yet.
 */
export async function verifyWebhook(rawBody: string | Uint8Array, signature: string, secrets: string | string[], now = Date.now()): Promise<WebhookEvent> {
  const parts = signature.split(",").map((p) => p.trim().split("=", 2) as [string, string | undefined]);
  const time = parts.find(([k]) => k === "t")?.[1] ?? "";
  if (!/^\d+$/.test(time) || Math.abs(now / 1000 - Number(time)) > TOLERANCE_S) throw new TradeGlotError("webhook: the time is missing or more than 5 minutes off");
  const encode = new TextEncoder();
  const body = typeof rawBody === "string" ? encode.encode(rawBody) : rawBody;
  const head = encode.encode(`${time}.`);
  const signed = new Uint8Array(head.length + body.length);
  signed.set(head);
  signed.set(body, head.length);
  const given = parts.filter(([k, v]) => k === "v1" && /^[0-9a-f]{64}$/.test(v ?? "")).map(([, v]) => bytes(v as string));
  for (const secret of [secrets].flat()) {
    if (!secret) throw new TradeGlotError("webhook: the secret is empty");
    const key = await crypto.subtle.importKey("raw", encode.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
    for (const mac of given) if (await crypto.subtle.verify("HMAC", key, mac, signed)) return JSON.parse(new TextDecoder().decode(body)) as WebhookEvent;
  }
  throw new TradeGlotError("webhook: the signature does not match");
}

const bytes = (hex: string) => Uint8Array.from(hex.match(/../g) ?? [], (h) => parseInt(h, 16));
