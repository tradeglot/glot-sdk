"""Converts Pine Script to Glot and checks the result. No account needed.

    python examples/convert_pine.py my-script.pine
"""
import sys
from pathlib import Path

from tradeglot import TradeGlot

PINE = '//@version=6\nindicator("EMA")\nplot(ta.ema(close, 20))\n'
pine = Path(sys.argv[1]).read_text(encoding="utf-8") if len(sys.argv) > 1 else PINE

client = TradeGlot()
result = client.glot.convert_pine(pine)
print(result.glot)
for item in result.items:
    print(f"Pine line {item.line}: {item.severity}: {item.message}")
check = client.glot.check(result.glot)
print("The Glot source checks clean." if check.ok else check.diagnostics)
