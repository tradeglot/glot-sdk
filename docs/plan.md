# SDK plan (draft)

## Order of work

1. The OpenAPI description of the public API lands in `openapi/` with examples, validated in CI.
2. Generators are chosen per language and pinned; generated code goes in `*/generated/` and is never edited by hand (CI fails when generated files change without a contract change).
3. The hand-written layer per language: client construction, auth, pagination, retries, errors with the API's error codes.
4. Contract tests run each SDK against a mock server built from the same OpenAPI description.
5. Releases: one tag per SDK version, published to npm, PyPI and the Go module proxy.

## Rules

- No SDK method may let AI tools place real-money orders; scopes decide what a token can do, and AI tokens have no trading scope.
- Money and prices never pass through floating point.
- Every request and response type has an example in the OpenAPI description.
- Breaking changes need a new major version of the API first.

## Open questions

- Generators: openapi-generator, or smaller per-language tools with better output.
- Whether streaming (WebSocket) clients belong here or in separate packages.
