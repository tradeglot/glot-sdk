import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "openapi/generated/tradeglot.json").read_text(encoding="utf-8"))
METHODS = [re.sub("([A-Z])", r"_\1", t["method"]).lower() for t in SPEC["paths"]["/mcp"]["post"]["x-tools"]]


@pytest.fixture(scope="session")
def url():
    """scripts/mock_server.py, the same stand-in the other SDKs are tested with."""
    p = subprocess.Popen([sys.executable, ROOT / "scripts/mock_server.py"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    yield p.stdout.readline().strip()
    p.stdin.close()
    p.wait(5)
