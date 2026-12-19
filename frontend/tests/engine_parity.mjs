// Parity: frontend/lib/engine.ts vs backend/rules/engine.py on shared fixtures (python -m eval.engine_parity).
// Run: node frontend/tests/engine_parity.mjs [fixtures.json]   (Node >= 23 runs the .ts file directly)
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { evaluate, moneyTotal } from "../lib/engine.ts";

const here = dirname(fileURLToPath(import.meta.url));
const path = process.argv[2] || join(here, "engine_fixtures.json");
const { tables, schemes, cases } = JSON.parse(readFileSync(path, "utf8"));
const bySlug = Object.fromEntries(schemes.map((s) => [s.slug, s]));

let checked = 0, bad = 0;
const show = [];
for (const c of cases) {
  const got = evaluate(c.profile, schemes, tables, c.lang);
  for (let i = 0; i < c.expected.length; i++) {
    checked++;
    const e = c.expected[i], g = got[i];
    const ge = g && { slug: g.slug, verdict: g.verdict, reasons: g.reasons, missing: g.missing, also_check: g.also_check };
    if (JSON.stringify(ge) !== JSON.stringify(e)) {
      bad++;
      if (show.length < 5) show.push({ profile: c.profile, lang: c.lang, at: i, expected: e, got: ge });
    }
  }
  const m = moneyTotal(got, bySlug);
  checked++;
  if (JSON.stringify(m) !== JSON.stringify(c.money)) {
    bad++;
    if (show.length < 5) show.push({ profile: c.profile, lang: c.lang, money: { expected: c.money, got: m } });
  }
}
const pct = ((100 * (checked - bad)) / checked).toFixed(2);
console.log(`engine parity: ${checked - bad}/${checked} match (${pct}%) over ${cases.length} cases x ${schemes.length} schemes`);
if (bad) {
  console.log(JSON.stringify(show, null, 1));
  process.exit(1);
}
