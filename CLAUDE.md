# glot-sdk: rules for AI agents and developers

TypeScript, Python and Go SDKs for the TradeGlot public API, generated from `openapi/`. Plan only today: `docs/plan.md`.

## Commands
| Task | Command |
| --- | --- |
| Check before reporting done | `python3 scripts/check_repo_hygiene.py && python3 scripts/check_public.py` |

## Rules
- The OpenAPI description is the contract; generated code lives in `*/generated/` and is never edited by hand.
- Money and prices are decimal strings and decimal types, never floats.
- No method lets AI tools trade; AI tokens have no trading scopes.
- Public repository rules: no internal paths, records or plan details (`python3 scripts/check_public.py`).
- Docs, comments and commits in US English.
