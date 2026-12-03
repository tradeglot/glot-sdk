# Glot SDK

Client libraries for the TradeGlot public API in TypeScript, Python and Go, generated from one OpenAPI description so the three never drift.

> **Status: planned for a later Glot release.** The public web API does not exist yet, so there is no code here. For the local engine, use the Glot Engine Protocol client in the `glot-engine-protocol` repository.

## Plan

| Package | Language | Name (proposed) |
| --- | --- | --- |
| `typescript/` | TypeScript (Node and browsers) | `@tradeglot/sdk` |
| `python/` | Python 3.11+ | `tradeglot` |
| `go/` | Go 1.23+ | `github.com/tradeglot/glot-sdk/go` |

- **One source:** `openapi/tradeglot.yaml` (TGS-6, API and events) is the contract. Models and request code are generated; a thin hand-written layer adds pagination, retries with backoff, and typed errors.
- **Exact numbers:** prices and money are decimal strings in the API and decimal types in each SDK, never floats.
- **Scoped tokens:** every call uses a short-lived token with explicit scopes; tokens for AI tools have no trading scopes.
- **Versioning:** SDK major versions follow the API major version; within a major version only additions.

Details: [docs/plan.md](docs/plan.md).

License: Apache 2.0. Contributions need a signed [CLA](CLA.md); see [CONTRIBUTING.md](CONTRIBUTING.md). Names and logos: [TRADEMARKS.md](TRADEMARKS.md).
