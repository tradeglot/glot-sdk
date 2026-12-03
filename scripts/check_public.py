#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Checks for a repository that is, or will become, public.

1. Every relative Markdown link points at a file in this repository.
2. No text file names private TradeGlot paths, repositories or internal records.

Usage (from the repository root): python3 scripts/check_public.py
Standard library only.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT_EXT = {".md", ".json", ".ts", ".js", ".mjs", ".py", ".toml", ".yml", ".yaml", ".glot", ".txt", ".wit", ".rs"}
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
# Names that exist only in private repositories or internal records.
PRIVATE_RE = re.compile(
    r"docs/(adr|plan|integrations|architecture|business|contracts|design|glot-spec)/"
    r"|glot-core|tradeglot/tradeglot|glot-studio-official|scripts/find\.py"
    r"|\bADR-\d{4}\b|\bdecision \d+\.\d+\b|\b(Trader|Pro|Free) plan\b"
)
SKIP = {Path("scripts/check_public.py")}


def files() -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        paths = [ROOT / p for p in out.splitlines()]
    except (subprocess.CalledProcessError, FileNotFoundError):
        paths = list(ROOT.rglob("*"))
    skip_parts = {".git", "node_modules", ".venv", "dist"}
    return [p for p in paths if p.is_file() and p.suffix in TEXT_EXT
            and not skip_parts.intersection(p.relative_to(ROOT).parts)
            and p.relative_to(ROOT) not in SKIP]


def main() -> int:
    problems = []
    for f in files():
        rel = f.relative_to(ROOT)
        for n, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if PRIVATE_RE.search(line):
                problems.append(f"{rel}:{n}: private reference: {PRIVATE_RE.search(line).group(0)}")
            if f.suffix != ".md":
                continue
            for target in LINK_RE.findall(line):
                if re.match(r"^[a-z]+:", target) or target.startswith("#"):
                    continue
                resolved = (f.parent / target.split("#", 1)[0]).resolve()
                if ROOT != resolved and ROOT not in resolved.parents:
                    problems.append(f"{rel}:{n}: link leaves the repository: {target}")
                elif not resolved.exists():
                    problems.append(f"{rel}:{n}: broken link: {target}")
    for p in problems:
        print(p)
    print(f"check_public: {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
