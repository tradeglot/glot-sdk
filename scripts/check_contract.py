#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Checks the contract: every example fits its schema, and no tool can trade or move money.

    python3 scripts/check_contract.py     needs PyYAML and jsonschema
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN = re.compile(r"place|send|submit|cancel|close|withdraw|transfer|deploy|propose")


def main() -> int:
    spec = yaml.safe_load((ROOT / "openapi/tradeglot.yaml").read_text(encoding="utf-8"))
    problems = []
    schemas = spec["components"]["schemas"]
    for name, schema in schemas.items():
        if "example" not in schema:
            problems.append(f"{name}: no example")
            continue
        whole = {"$ref": f"#/components/schemas/{name}", "components": spec["components"]}
        for e in Draft202012Validator(whole).iter_errors(schema["example"]):
            problems.append(f"{name}: example: {'/'.join(map(str, e.path))}: {e.message}")
        for prop, rule in schema["properties"].items():
            # `number` with format decimal: figures the server works out; still decimal types in the SDKs.
            if rule.get("type") == "number" and rule.get("format") != "decimal":
                problems.append(f"{name}.{prop}: a plain number; use a decimal string")
    for tool in spec["paths"]["/mcp"]["post"]["x-tools"]:
        if tool["result"] not in schemas:
            problems.append(f"{tool['name']}: unknown result {tool['result']}")
        if FORBIDDEN.search(tool["name"]) or tool["scope"] not in ("code", "market:read", "account:read"):
            problems.append(f"{tool['name']}: only code tools and reads belong in the SDK")
    for p in problems:
        print(p)
    print(f"contract: {len(schemas)} schemas, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
