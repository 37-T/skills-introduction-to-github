#!/usr/bin/env python3
"""Extract a balanced literal (object/array) from a JS file by marker.

Usage:
    python slice.py <source.js> <marker> <open_bracket> [-o out.js]

<marker> is a unique string like "a.CONFIG =" or 'ITEM_TABLE:'.
<open_bracket> is one of { [ (.

Handles line/block comments, single/double quotes, template literals, and
skips regex literals (heuristic: a "/" that follows a delimiter char and
closes on an unescaped "/" before end-of-line).
"""
import argparse, sys

ID_CHARS = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_$')

def find_balanced(s, start_idx, open_ch):
    close_ch = '}' if open_ch == '{' else (']' if open_ch == '[' else ')')
    depth = 0
    i = start_idx
    instr = None
    esc = False
    prev = ''
    while i < len(s):
        c = s[i]
        if instr:
            if esc:
                esc = False
            elif c == '\\':
                esc = True
            elif c == instr:
                instr = None
        else:
            if c == '/' and s[i+1:i+2] == '/':
                j = s.find('\n', i)
                i = j if j > 0 else len(s)
                prev = '\n'
                continue
            if c == '/' and s[i+1:i+2] == '*':
                j = s.find('*/', i)
                i = j + 2 if j > 0 else len(s)
                prev = ' '
                continue
            if c == '/' and (prev == '' or prev in '([{,;=:!&|?+-*%~^'):
                j = i + 1
                cls = False
                ok = False
                while j < len(s) and s[j] != '\n':
                    if s[j] == '\\':
                        j += 2
                        continue
                    if cls:
                        if s[j] == ']':
                            cls = False
                    else:
                        if s[j] == '[':
                            cls = True
                        elif s[j] == '/':
                            ok = True
                            break
                    j += 1
                if ok:
                    i = j + 1
                    prev = '/'
                    continue
            if c in '"\'`':
                instr = c
            elif c == open_ch:
                depth += 1
            elif c == close_ch:
                depth -= 1
                if depth == 0:
                    return i
        if c not in ' \t\r':
            prev = c
        elif c == '\n':
            prev = '\n'
        i += 1
    return -1

def extract(src, marker, open_ch):
    mi = src.find(marker)
    if mi < 0:
        raise SystemExit(f'marker not found: {marker}')
    ei = src.find(open_ch, mi + len(marker))
    if ei < 0:
        raise SystemExit(f'no {open_ch!r} after marker')
    ej = find_balanced(src, ei, open_ch)
    if ej < 0:
        raise SystemExit('unbalanced literal')
    return src[ei:ej+1]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('source')
    ap.add_argument('marker')
    ap.add_argument('open_bracket', choices=['{', '[', '('])
    ap.add_argument('-o', '--out')
    a = ap.parse_args()
    src = open(a.source, encoding='utf-8', errors='replace').read()
    lit = extract(src, a.marker, a.open_bracket)
    if a.out:
        open(a.out, 'w', encoding='utf-8').write(lit)
        print(f'{len(lit)} bytes -> {a.out}')
    else:
        sys.stdout.write(lit)

if __name__ == '__main__':
    main()
