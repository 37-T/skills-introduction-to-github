#!/usr/bin/env python3
"""Generate a Node harness that evaluates extracted JS slices with browser
stubs and dumps results to JSON.

Usage:
    python build_harness.py --slices "NAME1=lit1.js,NAME2=lit2.js" \
        --deps table1.json,table2.json --order NAME2,NAME1 -o _harness.mjs \
        [--as name=dep.json ...]

Dependencies are loaded into the registry object `a` (keys = basename without
extension unless --as given; top-level keys of dep JSON files are also merged
into `a`, so a single multi-table dep file just works). Evaluation order
matters: list modules whose results other modules read first.

Evaluation strategy per slice (auto-retry on ReferenceError with magic-Proxy
stubs for unknown identifiers, up to 12 rounds):
    1. return (<literal>)            # plain object/array literal
    2. return (function ()<literal>)()   # IIFE body slice
    3. return (async ()<literal>)()      # async IIFE body slice
Results written to <harness-name>.json next to the harness.
"""
import argparse, json, os

STUBS = r'''
const _def = (k, v) => { try { Object.defineProperty(globalThis, k, { value: v, writable: true, configurable: true }); } catch (e) { try { globalThis[k] = v; } catch (e2) {} } };
const _fn = () => {};
const _obj = new Proxy(function(){}, { get: () => _obj, apply: () => _obj });
const mkEl = () => new Proxy({}, { get: (t,k) => (k === "style" ? {} : (typeof k === "string" && /^[a-z]+$/.test(k) ? _fn : undefined)), set: () => true });
_def("document", new Proxy({}, { get: (t,k) => {
  if (k === "documentElement" || k === "body" || k === "head") return mkEl();
  if (["createElement","getElementById","querySelector","querySelectorAll","createTextNode"].includes(k)) return (...a) => mkEl();
  return _fn;
}, set: () => true }));
_def("navigator", { userAgent: "stub", language: "en", languages: ["en"], webdriver: false });
_def("localStorage", { getItem: () => null, setItem: () => {}, removeItem: () => {} });
_def("sessionStorage", { getItem: () => null, setItem: () => {}, removeItem: () => {} });
_def("matchMedia", () => ({ matches: false, addEventListener: _fn, addListener: _fn }));
_def("location", { href: "https://localhost/", origin: "https://localhost", pathname: "/", search: "", hash: "", hostname: "localhost", replace: _fn });
_def("history", { replaceState: _fn, pushState: _fn });
_def("addEventListener", _fn);
_def("removeEventListener", _fn);
_def("setInterval", () => 0);
_def("setTimeout", () => 0);
_def("clearInterval", _fn);
_def("requestAnimationFrame", () => 0);
_def("CustomEvent", function(n,o){ this.type = n; Object.assign(this, o||{}); });
_def("Audio", function(){ return { play: () => {}, pause: () => {}, addEventListener: _fn }; });
_def("performance", { now: () => 0, memory: {} });
_def("screen", { width: 0, height: 0 });
_def("fetch", async () => ({ ok: false, json: async () => ({}) }));
'''

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--slices', required=True, help='NAME=file.js pairs, comma separated')
    ap.add_argument('--deps', default='', help='JSON files to load into registry a (key=basename)')
    ap.add_argument('--as', dest='aliases', default='', help='override dep keys: file.json=KEY,...')
    ap.add_argument('--order', required=True, help='evaluation order, comma separated')
    ap.add_argument('-o', '--out', default='_harness.mjs')
    ap.add_argument('--result', default=None, help='result JSON path (default: alongside harness)')
    a = ap.parse_args()

    slices = {}
    for pair in a.slices.split(','):
        name, f = pair.split('=')
        slices[name.strip()] = f.strip()
    deps = [f.strip() for f in a.deps.split(',') if f.strip()]
    alias = {}
    for pair in filter(None, a.aliases.split(',')):
        f, k = pair.split('=')
        alias[f.strip()] = k.strip()
    order = [x.strip() for x in a.order.split(',')]

    result_path = a.result or (os.path.splitext(a.out)[0] + '.json')

    lines = ['import fs from "node:fs";', 'const a = {};', STUBS]
    lines.append('const __merged = {};')
    for f in deps:
        key = alias.get(f, os.path.splitext(os.path.basename(f))[0])
        abspath = os.path.abspath(f)
        lines.append(f'a["{key}"] = JSON.parse(fs.readFileSync({json.dumps(abspath)}, "utf8"));')
        lines.append(f'Object.assign(__merged, a["{key}"]);')
    lines.append('Object.assign(a, __merged);  // merge top-level keys so multi-table dep files just work')
    lines.append('''
const _m = new Proxy(function(){}, {
  get: (t,k) => { if (k === Symbol.toPrimitive) return () => 0; return _m; },
  apply: () => _m, construct: () => _m, set: () => true, has: () => true
});
async function evalModule(name, lit) {
  const wrapped = [
    "return (" + lit + ")",
    "return (function ()" + lit + ")()",
    "return (async ()" + lit + ")()",
  ];
  for (const w of wrapped) {
    let extra = [];
    for (let i = 0; i < 12; i++) {
      try {
        return new Function("a", ...extra.map(x => x[0]), w)(a, ...extra.map(x => x[1]));
      } catch (e) {
        const mm = /^(\\w+) is not defined$/.exec(e.message || "");
        if (mm && !extra.some(x => x[0] === mm[1])) { extra.push([mm[1], _m]); continue; }
        if (!(e instanceof SyntaxError)) console.error(name, "runtime:", e.message.slice(0, 120));
        break;
      }
    }
  }
  return null;
}
''')
    for m in order:
        lit = open(slices[m], encoding='utf-8').read()
        fn = json.dumps(lit)
        lines.append(f'a["{m}"] = await evalModule("{m}", {fn});')
        lines.append(f'console.log("{m}", a["{m}"] ? "OK" : "NULL");')
    lines.append('const out = {}; for (const m of ' + json.dumps(order) + ') out[m] = a[m] ?? null;')
    lines.append(f'fs.writeFileSync({json.dumps(os.path.abspath(result_path))}, JSON.stringify(out));')
    open(a.out, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
    print(f'harness -> {a.out} (result -> {result_path})')

if __name__ == '__main__':
    main()
