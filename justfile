# One command an agent runs before reporting done. `just py=.venv/bin/python check` uses a virtual environment.
set shell := ["bash", "-euo", "pipefail", "-c"]
py := "python3"

check: contract typescript python go hygiene

# Needs Go (gofmt) and: pip install pyyaml jsonschema pytest mypy
contract:
    @{{py}} scripts/check_contract.py
    @{{py}} scripts/generate.py --check

typescript:
    @cd typescript && npm ci --silent --no-audit --no-fund && npm run -s typecheck && npm run -s build && npm test --silent

python:
    @cd python && {{py}} -m mypy && {{py}} -m pytest -q

go:
    @cd go && test -z "$(gofmt -l .)" && go vet ./... && go test ./...

hygiene:
    @python3 scripts/check_repo_hygiene.py
    @python3 scripts/check_public.py | tail -n 20
