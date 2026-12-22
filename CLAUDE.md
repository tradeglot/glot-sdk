# glot-sdk: rules for AI agents and developers

TypeScript, Python and Go SDKs for the TradeGlot public API, with types generated from one contract. Design: `docs/plan.md`. Releases: `docs/releasing.md`.

## Commands
| Task | Command |
| --- | --- |
| Check before reporting done | `just check` (contract, all three SDKs, repository checks) |
| Test one SDK | `just typescript`, `just python` or `just go` |
| After editing `openapi/tradeglot.yaml` | `python3 scripts/check_contract.py && python3 scripts/generate.py` |
| Try it against the live API, no account | `node typescript/examples/convert-pine.ts` |
| Python setup | `python3 -m venv .venv && .venv/bin/pip install pyyaml jsonschema pytest mypy`, then `just py=$PWD/.venv/bin/python check` |

## Layout
| Path | Responsibility |
| --- | --- |
| `openapi/tradeglot.yaml` | The contract: paths, hosted tools (`x-tools`), schemas with examples |
| `scripts/generate.py` | Writes `*/generated/`, `go/types_generated.go` and `openapi/generated/tradeglot.json` |
| `scripts/mock_server.py` | Stand-in API built from the examples; every SDK's tests start it |
| `typescript/src`, `python/src/tradeglot`, `go/` | Hand-written layer: HTTP, sign-in, client, webhooks |

## Rules
- The contract describes what the servers answer today. Change it first, regenerate, then change all three SDKs and their tests in the same pull request.
- Never edit generated files by hand.
- Prices and money are decimal strings and decimal types, never floats.
- Only code tools and reads: no method places, drafts, changes or cancels an order, or moves funds (`check_contract.py` refuses it).
- No run-time dependencies in any SDK.
- Never retry a token request: a refresh token sent twice ends the person's sign-in.
- Publishing and making this repository public need the owner's approval.
- Public repository rules: no internal paths, records or plan details (`python3 scripts/check_public.py`).
- Docs, comments and commits in US English.
