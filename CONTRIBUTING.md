# Contributing to Glot SDK

The three SDKs share one contract, [`openapi/tradeglot.yaml`](openapi/tradeglot.yaml). How they fit together: [docs/plan.md](docs/plan.md).

## Ways to help

| You want to | Do this |
| --- | --- |
| Report a bug or an unclear text | Open an issue. Quote the file and, for code, the smallest input that shows the problem. |
| Fix a typo, a broken link or a small bug | Open a pull request directly. |
| Propose a larger change | Open an issue first so the maintainers can say whether it fits. |

## Rules for every pull request

- Sign the [CLA](CLA.md) once.
- A change to the API surface goes into the contract first, then into all three SDKs with tests.
- Run `just check` before you push; CI runs the same checks.
- Write in standard English (US spelling). Numbers use the international format (4,116.40).
- One topic per pull request. Files under 400 lines, functions under about 80 lines.
- Trading content: no profit promises, and every statement about performance carries the risk. Nothing here lets AI place a real-money order or puts a language model in the real-time decision loop; changes that do are out of scope.

## Code of conduct

Be respectful and specific. Criticize designs, not people. Maintainers may hide or lock comments that are abusive, off topic or promotional (including signal selling and profit claims).
