#!/usr/bin/env bash
# Run a command with the pinned Go in PATH: scripts/with_go.sh go test ./...
# CI uses this instead of actions/setup-go, because not every runner supports that action.
# Go is unpacked into .tools/ in this repository (git-ignored); nothing is installed on the machine.
set -euo pipefail
version=1.23.12
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64) platform=darwin-arm64 sum=5bfa117e401ae64e7ffb960243c448b535fe007e682a13ff6c7371f4a6f0ccaa ;;
  Darwin-x86_64) platform=darwin-amd64 sum=0f6efdc3ffc6f03b230016acca0aef43c229de022d0ff401e7aa4ad4862eca8e ;;
  Linux-x86_64) platform=linux-amd64 sum=d3847fef834e9db11bf64e3fb34db9c04db14e068eeb064f49af747010454f90 ;;
  Linux-aarch64) platform=linux-arm64 sum=52ce172f96e21da53b1ae9079808560d49b02ac86cecfa457217597f9bc28ab3 ;;
  *) echo "with_go.sh: no pinned Go for $(uname -sm)" >&2; exit 1 ;;
esac
home="$root/.tools/go-$version-$platform"
if [ ! -x "$home/go/bin/go" ]; then
  mkdir -p "$root/.tools"
  work="$(mktemp -d "$root/.tools/download.XXXXXX")"
  trap 'rm -rf "$work"' EXIT
  curl -fsSL --retry 3 -o "$work/go.tar.gz" "https://dl.google.com/go/go$version.$platform.tar.gz"
  python3 - "$work/go.tar.gz" "$sum" <<'PY'
import hashlib, sys
found = hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()
if found != sys.argv[2]:
    sys.exit(f"with_go.sh: checksum mismatch, got {found}")
PY
  mkdir "$work/out"
  tar -xzf "$work/go.tar.gz" -C "$work/out"
  rm -rf "$home"
  mv "$work/out" "$home"
  rm -rf "$work"
  trap - EXIT
fi
export GOROOT="$home/go" GOTOOLCHAIN=local PATH="$home/go/bin:$PATH"
exec "$@"
