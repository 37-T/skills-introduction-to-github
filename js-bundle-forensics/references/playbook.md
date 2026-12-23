# Playbook — field manual for JS bundle forensics

Everything below was validated end-to-end on a real ~4.5 MB single-bundle
idle game. Commands assume Windows PowerShell + Node 20+ + Python 3.11+
(`grep -n` works the same on bash).

## 0. Mindset

Production bundles are minified, not obfuscated, 95% of the time. Your real
enemies are: (a) scope-local names rebound everywhere, (b) shared registries
mutated at eval time, (c) literals that reference outer-scope helpers. The
pipeline below attacks exactly those three.

## 1. Recon

```powershell
curl.exe -sL "https://game.example/" -o index.html
# read index.html: boot script, then bundle URLs (often content-hashed names)
Select-String -Path index.html -Pattern '\.js'
curl.exe -sL "https://cdn.example/boot.js" -o boot.js
Select-String -Path boot.js -Pattern '\.js|\.css'   # finds bundle manifest
curl.exe -sL "https://cdn.example/bundle/app.<hash>.js" -o app.min.js
curl.exe -s -o NUL -w "%{http_code}" "https://cdn.example/bundle/app.<hash>.js.map"  # sourcemap?
```

Sourcemap 404 is normal (don't expect it). Record: bundle count, sizes, boot
load order (it defines eval order for later).

## 2. Beautify + module map

```powershell
npx --yes js-beautify -f app.min.js -o app.beauty.js
# line count -> scale of the job (169k lines ≈ one working session)
```

Module map (registry pattern `a.NAME =` / `get NAME()` is extremely common):

```powershell
Select-String -Path app.beauty.js -Pattern '^\s*get ([A-Za-z_$][\w$]*)\(\)' | ...
Select-String -Path app.beauty.js -Pattern '(?:^|[\s,;])a\.([A-Z][\w$]*)\s*=' | ...
```

Save as `module-map.txt`. This is the table of contents; every later finding
cites these line numbers. Also grep a few domain words (`catch`, `damage`,
`level`, `shop`, `save`) to locate engines early.

## 3. Data tables (slice → evaluate)

Constants usually sit in one giant `CONFIG` object plus sibling literal
tables (dex, items, moves, encounter tables, story chapters).

```powershell
python scripts/slice.py app.beauty.js "a.CONFIG =" "{" -o CONFIG.lit.js
python scripts/slice.py app.beauty.js "a.POKEDEX =" "[" -o POKEDEX.lit.js
```

Validate: slice size should be plausible (KB-scale per table; a few hundred
bytes means the balancer tripped - check regex/quote handling).

Build and run the harness (deps = previously dumped tables, so slices that
read `a.X` at eval time work):

```powershell
python scripts/build_harness.py --slices "MOVES=MOVES.lit.js,STORY=STORY.lit.js" --deps tables.json --order MOVES,STORY -o _harness.mjs
node _harness.mjs
```

Interpreting results:
- `OK` + sane JSON → done.
- `NULL` + `runtime: X is not defined` → the slice references outer-scope
  helpers; the retry loop stubs them with a magic Proxy. If the RESULT then
  contains those stubs' shadow (NaN values, nested proxies), the data is
  garbage → read the slice manually instead. Verify by sampling numbers.
- Slices that MUTATE shared registries (inject entries, define aliases) must
  be evaluated in dependency order and you may want the mutated registry, not
  the return value.

Then post-process JSON into named/percentage-expanded forms with short Python
scripts (id→name joins, weight normalization).

## 4. Formula archaeology

Workflow: constants first, consumers second.

1. Dump CONFIG keys with values (`python -c json.load...`). Grep the list for
   UPPER_SNAKE names - the names are the design doc (`SHINY_RATE`,
   `CRIT_CHANCE`, `ENEMY_DAMAGE`...).
2. For each constant, grep usages; read 10-30 lines around each hit. The
   enclosing function is the formula.
3. Classic monster-RPG formulas: damage ≈ `(2L/5+2)*P*A/D/50+2` × STAB ×
   effectiveness × crit × rand; stat ≈ `floor(2*base*L/100)+5`; HP adds
   `+L+10`. Verify against code instead of assuming - games add rank
   multipliers, level-scaled HP inflation, and per-kind damage modifiers
   (wild/trainer/boss).
4. Boss mechanics: grep the boss config block (`BOSS_*`, `FADE`, `RESIST`,
   `RAGE`) and its consumers - these encode anti-cheese rules worth
   documenting separately.
5. Level pacing: find `xpForNext`/`levelAt`/`bandOf` analogues; note
   per-chapter offsets and caps.

Naming discipline: minified helpers (`Je`, `yo`, `rt`) are scope-local. Give
them descriptive names in your report ONLY after reading ≥2 usage sites.

## 5. RNG identification

Grep for magic constants:

| constant seen | algorithm |
|---|---|
| `1779033703` + `3144134277` + `Math.imul(...2654435761...)` | cyrb53 family |
| `-1640531527` / `0x9E3779B9` | murmur / xxhash family |
| `Math.imul(x ^ x>>>15, 2246822507)` | cyrb finalizer |
| `((seed += 0x6D2B79F5) | 0)` | mulberry32 |
| `16807`, `48271` | LCG (weak - seedable, replayable) |

Then check the seed source: `Math.random()` (non-deterministic) vs user-id
derived (`hash(userId|key|counter)`) → deterministic, replayable.
Deterministic RNG is a feature worth documenting (QA reproducibility) - note
the seed key layout and where counters increment.

## 6. Save format

1. Find the key: grep the constant near `localStorage.getItem`.
2. Find save/serialize functions (`JSON.stringify` at save, plus any
   array-packing/serializer module - look for base36 `parseInt(x, 36)` pairs,
   index-table builders, gzip via `DecompressionStream`).
3. Document: storage key, per-entity on-disk shape (packed arrays vs
   objects), optional fields omitted when default, migration paths (URL-hash
   import, version fields), and where "old save preserved" copies live.

## 7. Report template

- `REPORT.md` - master doc: architecture map (module → line numbers), core
  formulas, key constants table, links to per-domain docs.
- Per-domain docs (battle / maps / economy / meta) - each: mechanism → exact
  formula → constants table → line citations → "what this means for design".
- Data dumps as JSON (named + normalized percentages), NOT screenshots of
  tables. JSON is re-usable by simulators.
- Line-number index at the end of the master doc (formula → file:line).

## 8. Publishing / anonymization

- Strip: product names, URLs, CDN hosts, API keys, backend hosts, and any
  string that identifies the analyzed game from skill code and docs.
- Keep: algorithms, generic patterns, script code (they are game-agnostic).
- State the responsible-use boundary (static client analysis only; respect
  copyright/ToS; findings for learning/interop/design reference).
