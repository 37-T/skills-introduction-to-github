# js-bundle-forensics

A [Codex skill](https://github.com/openai/codex) for analyzing production
minified JavaScript bundles — typically browser games — and turning them into
structured, line-cited reports plus reusable JSON data.

## What it does

- Recon: entry page → boot script → bundle enumeration → sourcemap check
- Beautify and build a module map (line-number table of contents)
- Extract data tables via a regex/string/comment-aware balanced-literal slicer
- Evaluate slices in Node with a browser-stub harness (auto-stubs unknown
  identifiers with a magic Proxy, retries on ReferenceError)
- Formula archaeology guided by constant names, with semantics verified at
  usage sites
- RNG scheme identification (hash-constant table), save-format analysis
- Outputs: per-domain markdown reports + normalized JSON dumps

## Install

Copy this `js-bundle-forensics/` folder into your skills directory:

```powershell
Copy-Item -Recurse .\js-bundle-forensics "$env:USERPROFILE\.codex\skills\"
```

Then ask Codex to analyze a bundle; the skill activates on bundle-forensics
requests, or invoke it explicitly by name.

## Scripts

- `scripts/slice.py` — balanced literal extraction by marker
- `scripts/build_harness.py` — Node harness generator (stubs + retry + JSON dump)

Both are dependency-free (Python stdlib; generated harness uses Node only).

## Validation

Scripts were validated end-to-end against a real production idle-game bundle:
slice sizes matched a hand-verified extraction byte-for-byte, and the harness
reproduced a known runtime-module result (28 generated ids) under the stub
environment.

## Responsible use

Static analysis of client-shipped code for learning, interoperability,
security review, and design reference. Respect the analyzed product's
copyright and terms of service; do not redistribute extracted assets or use
findings to cheat in multiplayer products.

## License

MIT
