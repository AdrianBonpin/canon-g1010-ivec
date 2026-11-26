#!/usr/bin/env python3
"""Set real printable areas on every page size in a Gutenprint PPD.

v1 missed 56 sizes because their PPD labels contain spaces ("CD - 5 inch",
"B5 ISO") and the regex used \\S+?. Those kept a full-sheet ImageableArea, so
CUPS reported zero margins for them and macOS kept inventing .Borderless
variants.
"""
import json, re, shutil, sys

ppd, tables_path = sys.argv[1], sys.argv[2]
tables = json.load(open(tables_path))
src = open(ppd).read()
shutil.copy(ppd, ppd + '.orig-v2')

canon = {}
for s in tables['sizes'].values():
    if 'ia' in s and not s['key'].endswith('.FullBleed'):
        canon[(round(s['w']), round(s['h']))] = s['ia']

pages = {}
for m in re.finditer(r'^\*PageSize (\S+?)/[^:]*:\s*"<</PageSize\[([0-9.]+) ([0-9.]+)\]', src, re.M):
    pages[m.group(1)] = (float(m.group(2)), float(m.group(3)))

# key/label prefix may contain spaces and a colon only at the end of the label
pat = re.compile(r'^\*ImageableArea (\S+?)/([^:]*):\s*"([0-9.]+) ([0-9.]+) ([0-9.]+) ([0-9.]+)"', re.M)

changed, kept, skipped = [], 0, []
def repl(m):
    global kept
    key, label = m.group(1), m.group(2)
    l, b, r, t = [float(x) for x in m.groups()[2:]]
    if key not in pages:
        skipped.append(key); return m.group(0)
    if key.startswith('CD'):          # printable discs, margins N/A
        skipped.append(key); return m.group(0)
    w, h = pages[key]
    if not (l < 1 and b < 1 and r > w - 1 and t > h - 1):
        kept += 1                     # already has real margins
        return m.group(0)
    ia = canon.get((round(w), round(h)))
    if ia is None:                    # unknown size: PPD's own *HWMargins insets
        nl, nb, nr, nt = l + 9.64, b + 14.17, r - 9.64, t - 8.50
        src_tag = 'default'
    else:
        nl, nb, nr, nt = ia
        src_tag = 'canon'
    changed.append(f'{key:16} {round(w)}x{round(h)}  -> {nl:.2f} {nb:.2f} {nr:.2f} {nt:.2f}  [{src_tag}]')
    return f'*ImageableArea {key}/{label}:"{nl:.2f} {nb:.2f} {nr:.2f} {nt:.2f}"'

out = pat.sub(repl, src)
open(ppd, 'w').write(out)
print(f'updated {len(changed)}, already had margins {kept}, skipped {len(skipped)}')
for c in changed: print('  ' + c)
