import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { after } from "node:test";
import { fileURLToPath } from "node:url";

const root = new URL("../../", import.meta.url);
const spec = JSON.parse(readFileSync(new URL("openapi/generated/tradeglot.json", root), "utf8"));

/** The contract's example of a type. */
export const example = (name: string) => spec.components.schemas[name].example;
/** Method names of the SDK for every hosted tool in the contract. */
export const methods: string[] = spec.paths["/mcp"].post["x-tools"].map((t: { method: string }) => t.method);

/** Starts scripts/mock_server.py; it stops with the test file. */
export async function mock(): Promise<string> {
  const child = spawn("python3", [fileURLToPath(new URL("scripts/mock_server.py", root))], { stdio: ["pipe", "pipe", "inherit"] });
  after(() => child.stdin.end());
  for await (const line of child.stdout) return String(line).trim();
  throw new Error("the mock server did not start");
}
