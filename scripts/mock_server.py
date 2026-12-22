#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""A stand-in for the TradeGlot API, built from the contract's own examples.

The tests of all three SDKs start it, so the SDKs are held to the same answers:

    python3 scripts/mock_server.py        prints its address, serves until its stdin closes

It plays TradeGlot's three hosts at once. Behavior the tests rely on:
- hosted tools need `Bearer test-token`; anything else is 401
- symbol `BUSY`: 429 with `Retry-After: 0` once, then the answer; symbol `NOPE`: a tool error
- refresh token `test-refresh` works once; a used one is `invalid_grant`
- `GET /requests` lists the calls so far
"""
from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

SPEC = json.loads((Path(__file__).resolve().parent.parent / "openapi/generated/tradeglot.json").read_text(encoding="utf-8"))
SCHEMAS = SPEC["components"]["schemas"]
TOOLS = {t["name"]: t for t in SPEC["paths"]["/mcp"]["post"]["x-tools"]}
PUBLIC = {t["anonymous"]: t for t in TOOLS.values() if "anonymous" in t}
state = {"busy": False, "refresh": {"test-refresh"}, "requests": []}
lock = threading.Lock()


def example(name: str):
    return SCHEMAS[name]["example"]


def argument_error(schema: dict, args: dict) -> str | None:
    """A small JSON Schema check: required and unknown names, enums, and the type of each value."""
    if "$ref" in schema:
        schema = SCHEMAS[schema["$ref"].rsplit("/", 1)[1]]
    types = {"string": str, "integer": int, "boolean": bool}
    for name in schema.get("required", []):
        if name not in args:
            return f"missing {name}"
    for name, value in args.items():
        rule = schema["properties"].get(name)
        if rule is None:
            return f"unknown {name}"
        if "enum" in rule and value not in rule["enum"] or "const" in rule and value != rule["const"]:
            return f"bad {name}"
        if "type" in rule and not isinstance(value, types[rule["type"]]):
            return f"{name} must be {rule['type']}"
    return None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def send(self, status: int, body, headers: dict | None = None):
        data = json.dumps(body).encode()
        self.send_response(status)
        for k, v in {"content-type": "application/json", "content-length": str(len(data)), **(headers or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def body(self) -> str:
        return self.rfile.read(int(self.headers.get("content-length") or 0)).decode()

    def do_GET(self):
        url = urlsplit(self.path)
        query = dict(parse_qsl(url.query))
        if url.path == "/requests":
            return self.send(200, state["requests"])
        with lock:
            state["requests"].append({"path": url.path, "query": query, "authorization": self.headers.get("authorization")})
        if url.path == "/api/feed/v1/calendar":
            if query.get("impact") not in (None, "low", "medium", "high"):
                return self.send(400, {"error": "impact: the lowest to include, one of low, medium, high"})
            return self.send(200, example("Calendar"))
        if url.path == "/scripts":
            page = example("ScriptPage")
            return self.send(200, {**page, "more": query.get("page", "0") == "0"})
        if url.path == "/scripts/lan/ema-ribbon":
            return self.send(200, {"script": example("ScriptDetail")})
        if url.path == "/scripts/lan/ema-ribbon/source":
            return self.send(200, example("ScriptSource"))
        if url.path == "/scripts/lan/hidden/source":
            return self.send(403, {"error": "code_hidden"})
        return self.send(404, {"error": "not_found"})

    def do_POST(self):
        path, text = urlsplit(self.path).path, self.body()
        if path == "/mcp":
            if self.headers.get("authorization") != "Bearer test-token":
                return self.send(401, {"error": "sign_in_required"})
            return self.rpc(json.loads(text), TOOLS)
        if path == "/api/mcp":
            return self.rpc(json.loads(text), PUBLIC)
        if path == "/oauth/register":
            return self.send(201, {**example("ClientRegistration"), "redirect_uris": json.loads(text)["redirect_uris"]})
        if path == "/oauth/token":
            return self.token(dict(parse_qsl(text)))
        if path == "/oauth/revoke":
            return self.send(200, {})
        return self.send(404, {"error": "not_found"})

    def token(self, form: dict):
        if form.get("client_id") != "tgc_example":
            return self.send(400, {"error": "invalid_grant", "error_description": "client or redirect mismatch"})
        if form.get("grant_type") == "authorization_code":
            ok = form.get("code") == "test-code" and len(form.get("code_verifier", "")) >= 43 and "redirect_uri" in form
        else:
            with lock:
                ok = form.get("refresh_token") in state["refresh"]
                state["refresh"].discard(form.get("refresh_token"))
        if not ok:
            return self.send(400, {"error": "invalid_grant", "error_description": "refresh token reused; sign in again"})
        return self.send(200, example("TokenResponse"))

    def rpc(self, msg: dict, tools: dict):
        def fail(code, message):
            return self.send(200, {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": code, "message": message}})

        def result(value):
            return self.send(200, {"jsonrpc": "2.0", "id": msg["id"], "result": value})

        if msg["method"] == "tools/list":
            return result({"tools": [{"name": n, "description": t["method"], "inputSchema": t["args"]} for n, t in tools.items()]})
        tool, args = tools.get(msg["params"]["name"]), msg["params"].get("arguments", {})
        if tool is None:
            return fail(-32602, f"unknown tool: {msg['params']['name']}")
        problem = argument_error(tool["args"], args)
        if problem:
            return fail(-32602, problem)
        if args.get("symbol") == "BUSY":
            with lock:
                state["busy"] = not state["busy"]
                busy = state["busy"]
            if busy:
                return self.send(429, {"error": "too many calls, try again in a minute"}, {"retry-after": "0"})
        if args.get("symbol") == "NOPE":
            return result({"content": [{"type": "text", "text": "No TradeGlot reference price for NOPE."}], "isError": True})
        value = example(tool["result"])
        return result({"content": [{"type": "text", "text": json.dumps(value)}], "structuredContent": value})


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    print(f"http://127.0.0.1:{server.server_port}", flush=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    sys.stdin.read()


if __name__ == "__main__":
    main()
