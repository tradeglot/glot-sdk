// Converts Pine Script to Glot and checks the result. No account needed.
//   node examples/convert-pine.ts my-script.pine
import { readFileSync } from "node:fs";
import { TradeGlot } from "../src/index.ts"; // in your project: "@tradeglotnpm/sdk"

const file = process.argv[2];
const pine = file ? readFileSync(file, "utf8") : '//@version=6\nindicator("EMA")\nplot(ta.ema(close, 20))\n';

const tradeglot = new TradeGlot();
const { glot, items } = await tradeglot.glot.convertPine(pine);
console.log(glot);
for (const i of items) console.log(`Pine line ${i.line}: ${i.severity}: ${i.message}`);
const { ok, diagnostics } = await tradeglot.glot.check(glot);
console.log(ok ? "The Glot source checks clean." : diagnostics);
