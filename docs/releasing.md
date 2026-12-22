# Releasing

Nothing is published yet. A release needs the owner's approval, and this repository has to be public first: the npm and PyPI pages link to it, and the Go module is fetched from it.

Each SDK has its own version: `typescript/package.json` and `typescript/src/http.ts`, `python/src/tradeglot/_http.py`, `go/http.go`. Change it together with [CHANGELOG.md](../CHANGELOG.md), merge, then run the `release` workflow by hand on `main` and choose the SDK.

| SDK | Published as | Setup, once |
| --- | --- | --- |
| TypeScript | npm `@tradeglotnpm/sdk` | Secret `NPM_TOKEN` in the `release` environment |
| Python | PyPI `tradeglot` | A PyPI trusted publisher for this repository, workflow `release.yml`, environment `release` |
| Go | `github.com/tradeglot/glot-sdk/go` | None; the workflow pushes the tag `go/vX.Y.Z` |
