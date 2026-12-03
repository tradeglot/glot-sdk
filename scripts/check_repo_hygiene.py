#!/usr/bin/env python3
"""ADR-0014 repository hygiene checks for AI-friendly code repositories.

Checks:
  1. Source files over 800 lines (error) or over 400 lines (warning, listed only with --verbose).
  2. Hand edits to generated files: a changed file under generated/ or starting with a
     "GENERATED" header must come with a change to a contract file (schema, meta, proto).
  3. Root CLAUDE.md exists and is at most 60 lines; package CLAUDE.md files at most 30 lines;
     packages with more than 5 source files have a CLAUDE.md.

Usage:  python3 scripts/check_repo_hygiene.py [--base origin/main] [--verbose]
Exit code 1 when an error is found. Standard library only.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_EXT = {".rs", ".ts", ".tsx", ".js", ".mjs", ".py", ".go", ".swift", ".kt", ".css"}
SKIP_PARTS = {".git", "target", "node_modules", "dist", "generated", "corpus", "fixtures", "vendor"}
CONTRACT_HINTS = ("schema", "/meta/", ".proto", "openapi", "contracts/")
PACKAGE_ROOTS = ("crates", "packages", "apps", "converters")
WARN_LINES, MAX_LINES = 400, 800
ROOT_CTX_MAX, PKG_CTX_MAX = 60, 30


def git(*args: str) -> list[str]:
    try:
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []
    return [line for line in out.splitlines() if line]


def source_files() -> list[Path]:
    tracked = git("ls-files")
    paths = [ROOT / p for p in tracked] if tracked else list(ROOT.rglob("*"))
    return [p for p in paths if p.is_file() and p.suffix in SOURCE_EXT
            and not SKIP_PARTS.intersection(p.relative_to(ROOT).parts)]


def line_count(p: Path) -> int:
    with p.open("rb") as fh:
        return sum(1 for _ in fh)


def is_generated(p: Path) -> bool:
    if "generated" in p.parts:
        return True
    try:
        with p.open(encoding="utf-8", errors="ignore") as fh:
            return "GENERATED" in fh.readline()
    except OSError:
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    errors, warnings = [], []

    for p in source_files():
        n = line_count(p)
        rel = p.relative_to(ROOT)
        if n > MAX_LINES:
            errors.append(f"{rel}: {n} lines (limit {MAX_LINES}; split it or justify in the PR)")
        elif n > WARN_LINES:
            warnings.append(f"{rel}: {n} lines (aim under {WARN_LINES})")

    changed = git("diff", "--name-only", f"{args.base}...HEAD")
    if changed:
        contract_changed = any(h in c for c in changed for h in CONTRACT_HINTS)
        for c in changed:
            p = ROOT / c
            if p.exists() and is_generated(p) and not contract_changed:
                errors.append(f"{c}: generated file changed without a contract change; edit the source and regenerate")

    root_ctx = ROOT / "CLAUDE.md"
    if not root_ctx.exists():
        errors.append("CLAUDE.md missing at the repository root")
    elif line_count(root_ctx) > ROOT_CTX_MAX:
        errors.append(f"CLAUDE.md: {line_count(root_ctx)} lines (limit {ROOT_CTX_MAX})")

    for base in PACKAGE_ROOTS:
        for pkg in sorted((ROOT / base).glob("*/")) if (ROOT / base).is_dir() else []:
            ctx = pkg / "CLAUDE.md"
            n_src = sum(1 for p in pkg.rglob("*") if p.suffix in SOURCE_EXT
                        and not SKIP_PARTS.intersection(p.relative_to(pkg).parts))
            rel = pkg.relative_to(ROOT)
            if ctx.exists() and line_count(ctx) > PKG_CTX_MAX:
                errors.append(f"{rel}/CLAUDE.md: {line_count(ctx)} lines (limit {PKG_CTX_MAX})")
            elif not ctx.exists() and n_src > 5:
                errors.append(f"{rel}: {n_src} source files and no CLAUDE.md")

    for e in errors:
        print(f"error: {e}")
    if args.verbose:
        for w in warnings:
            print(f"warning: {w}")
    print(f"repo-hygiene: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
