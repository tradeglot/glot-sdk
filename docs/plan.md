# SDK design

## How it fits together

1. [`openapi/tradeglot.yaml`](../openapi/tradeglot.yaml) is the contract: REST paths, the hosted tools (`x-tools`), and one schema with an example per type. It describes what the servers answer today, not plans.
2. `scripts/generate.py` writes the types of all three SDKs. Generated files are never edited by hand; CI fails when they are out of date.
3. A thin hand-written layer per language adds sign-in, retries, paging and errors.
4. `scripts/mock_server.py` serves the contract's examples. The tests of all three SDKs run against it, so they cannot drift apart.

A small generator of our own was chosen over openapi-generator: the SDKs need no dependency at run time, decimals keep every digit, and most calls are tool calls, which general generators do not model.

## Rules

- Only code tools and reads. No method places, changes, cancels or drafts an order, or moves funds; `scripts/check_contract.py` refuses such a tool.
- Prices and money never pass through a float: text in TypeScript, `Decimal` in Python, `Decimal` (text) in Go. Exception: the figures `risk` works out (`risk`, `riskPct`, `rules`) arrive as JSON numbers and are plain numbers in TypeScript.
- Unknown fields are ignored, so the API can add fields without breaking a program.
- Calls that only read are retried after 429, 502, 503, 504 or a lost connection. Token requests and unknown tools are sent once. A `Retry-After` above 10 seconds is returned to the caller.
- The access token goes to the hub only, never to the other hosts, and redirects do not carry it.
- Breaking changes of the API or an SDK need a new major version after 1.0; before 1.0, a new minor version.

## Later

- Live price stream, once the API has a public one.
- Backtests, once the hosted server offers them.
- An asyncio client for Python, if people ask for it.
