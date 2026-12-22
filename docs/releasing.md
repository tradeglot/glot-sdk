# Releasing

Every release needs the owner's approval. What each version contains is in [CHANGELOG.md](../CHANGELOG.md).

Each SDK has its own version: `typescript/package.json` and `typescript/src/http.ts`, `python/src/tradeglot/_http.py`, `go/http.go`. Change it together with [CHANGELOG.md](../CHANGELOG.md), merge, then run the `release` workflow by hand on `main` and choose the SDK.

| SDK | Published as | Setup, once |
| --- | --- | --- |
| TypeScript | npm `@tradeglotnpm/sdk` | Secret `NPM_TOKEN`, a granular token with write access to the `@tradeglotnpm` scope. The workflow only stages the version: approve it under "Staged Packages" on npmjs.com |
| Python | PyPI `tradeglot` | A PyPI trusted publisher for this repository, workflow `release.yml`, environment `release` |
| Go | `github.com/tradeglot/glot-sdk/go` | None; the workflow pushes the tag `go/vX.Y.Z` |
