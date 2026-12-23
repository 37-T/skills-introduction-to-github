---
name: js-bundle-forensics
description: Analyze production minified JavaScript bundles (browser games, web apps) to extract data tables, numeric formulas, save formats, and RNG schemes into structured reports. Use when asked to reverse, analyze, or document how a client-side web game or app works from its shipped code.
metadata:
  short-description: Extract data tables and formulas from minified JS bundles
---

# JS Bundle Forensics

Systematically analyze a minified/production browser JS bundle and produce a
structured, line-cited report: architecture map, data tables, numeric formulas,
economy/progression design, RNG scheme, and save format. Field-tested on a
~4.5 MB single-bundle idle game; the same pipeline applies to most client-heavy
web apps.

## Ground rules

- Analysis target: **static shipped code the client already downloads**. Do not
  attack servers, bypass auth, or touch other players' data.
- Respect copyright and ToS: findings are for learning/interop/design reference;
  do not redistribute extracted assets or facilitate cheating.
- Cite every finding as `file:line` in the beautified source so claims are
  verifiable.

## Pipeline (in order)

1. **Recon** - fetch the entry HTML, find the boot script, enumerate bundle
   URLs, download all of them. Note total size and check `<name>.map`
   (sourcemap) availability.
2. **Beautify** - `npx js-beautify -f bundle.js -o bundle.beauty.js`. All later
   work cites line numbers in this file. Grep-driven from here on.
3. **Module map** - grep exported-registry patterns (e.g. `^\s*get (\w+)\(\)`,
   `\ba\.[A-Z]\w* ?=`) to list module assignments with line numbers. This is
   your table of contents; save it first.
4. **Slice data tables** - use `scripts/slice.py` to extract balanced object/
   array literals by marker. The slicer handles strings, template literals,
   line/block comments, and skips regex literals.
5. **Evaluate slices** - use `scripts/build_harness.py` to generate a Node
   harness that loads slices with a browser-stub environment. IIFEs that
   reference outer-scope helpers are auto-retried with magic-Proxy stubs on
   `ReferenceError`. Dump results as JSON. Anything that still fails: keep the
   raw slice and read it manually.
6. **Formula archaeology** - grep CONFIG-like constants first (`CAPTURE_`,
   `XP_`, `CRIT_`, `DAMAGE`...), then find consumers (`Select-String` / `grep`
   by constant name) to pin down semantics. Verify minified helper names by
   reading 2-3 usage sites before naming them in the report.
7. **RNG scheme** - search for hash constants (e.g. `1779033703`, `2654435761`,
   `Math.imul`) to identify cyrb/murmur variants; check whether seeds derive
   from user IDs (deterministic replay) or `Math.random`.
8. **Save format** - find the localStorage key, then the serializer
   (array-packing, base36/36-int packing, gzip+base64 in URL hash for
   migration).
9. **Report** - write per-domain documents (battle/economy/maps/meta) with a
   formula appendix and a master line-number index; export extracted tables as
   JSON.

## Pitfalls (each cost real time once)

- The brace balancer is the fragile piece: always keep regex-literal skipping
  ON; apostrophes inside translated strings break naive quote tracking.
- A slice that evals to an object full of `NaN`/proxies means it referenced
  outer-scope values - the JSON is garbage; fall back to manual reading.
- Object literals wrapped as `function {...}` need the parameter parens:
  `(function () {...})()`, not `(function {...})()`.
- Minified local names (`t`, `a`, `n`) are re-bound per scope. Never trust a
  mapping derived in one module for another.
- Some modules mutate shared registries at eval time (inject forms into the
  dex, register aliases). Evaluate in dependency order and keep the mutated
  registry, not the return value.

## Scripts

- `scripts/slice.py <source.js> <marker> <open_bracket> [-o out.js]` -
  balanced-literal extractor.
- `scripts/build_harness.py --slices <dir or name=lit.js,...> --deps <tables.json,...> --order A,B,C -o _harness.mjs` -
  generates `node`-runnable harness with browser stubs, retry-stub loop, and
  JSON dump.

## References

- `references/playbook.md` - the full field manual: recon commands, module-map
  greps, formula-archaeology patterns, RNG identification table, save-format
  analysis, report template, and anonymization guidance.
