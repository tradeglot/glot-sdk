"""Signs in through the browser, keeps the tokens in a file, and prints recent candles.

    python examples/sign_in.py
"""
import json
import os
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from tradeglot import Session, Tokens, TradeGlot, finish_sign_in, register_app, start_sign_in

FILE = Path(".tradeglot-session.json")  # holds secrets: keep it out of version control
REDIRECT = "http://127.0.0.1:8765/callback"
saved = json.loads(FILE.read_text()) if FILE.exists() else {}


def save(tokens=None):
    if tokens:
        saved["tokens"] = tokens.to_dict()
    with open(os.open(FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(saved, f)


def wait_for_browser() -> str:
    """Serves the redirect address until the browser comes back; returns the address it used."""
    came_back = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            ours = self.path.startswith("/callback")
            self.send_response(200 if ours else 404)
            self.end_headers()
            if ours:
                self.wfile.write(b"You can close this tab.")
                came_back.append(f"http://127.0.0.1:8765{self.path}")

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 8765), Handler) as server:
        while not came_back:
            server.handle_request()
    return came_back[0]


if "client_id" not in saved:
    saved["client_id"] = register_app("SDK example", [REDIRECT]).client_id
    save()
if "tokens" not in saved:
    start = start_sign_in(saved["client_id"], REDIRECT, ["code", "market:read"])
    print(f"Allow access in the browser. If it does not open, go to:\n\n{start.url}\n")
    webbrowser.open(start.url)
    save(finish_sign_in(saved["client_id"], REDIRECT, wait_for_browser(), start))

client = TradeGlot(Session(saved["client_id"], Tokens(**saved["tokens"]), save))
series = client.market.candles("XAUUSD", "H1", 5)
print(f"{series.source}, {series.status}. Not a broker quote.")
for c in series.candles:
    print(f"{c.time:%Y-%m-%d %H:%M} UTC  {c.open:,} {c.high:,} {c.low:,} {c.close:,}")
