#!/usr/bin/env python3
"""Replace Gutenprint's zero-margin ImageableArea with Canon's real printable box.

Gutenprint's G1000-series PPD declares 93 of 96 page sizes as "0 0 W H", i.e. the
whole sheet is printable. The printer physically cannot do that outside the
borderless sizes, so CUPS never shrinks content and edge content is clipped.

Printable boxes come from Canon's own G1000-series PPD (data/g1010-tables.json),
matched to Gutenprint's page sizes by sheet dimensions.
"""
import json, re, shutil, sys

ppd = sys.argv[1]
tables = json.load(open(sys.argv[2]))
src = open(ppd).read()

# Canon sizes keyed by rounded sheet dimensions
canon = {}
for s in tables['sizes'].values():
    if 'ia' not in s or s['key'].endswith('.FullBleed'):
        continue
    canon[(round(s['w']), round(s['h']))] = s

shutil.copy(ppd, ppd + '.orig-margins')

changed, missed = [], []
def fix(m):
    key, l, b, r, t = m.group(1), float(m.group(2)), float(m.group(3)), float(m.group(4)), float(m.group(5))
    w, h = round(r - l), round(t - b)
    want = canon.get((w, h))
    if not want:
        # unknown size: fall back to the PPD's own *HWMargins insets
        # (9.64 14.17 9.64 8.50), which is Canon's common minimum.
        if (l, b) != (0.0, 0.0):
            missed.append(f'{key} ({w}x{h}) already has margins, left alone')
            return m.group(0)
        missed.append(f'{key:18} {w}x{h}pt  default insets applied')
        return (f'*ImageableArea {key}:'
                f'"{l+9.64:.2f} {b+14.17:.2f} {r-9.64:.2f} {t-8.50:.2f}"')
    nl, nb, nr, nt = want['ia']
    changed.append(f'{key:18} {w}x{h}pt  {l:.2f},{b:.2f},{r:.2f},{t:.2f} -> {nl:.2f},{nb:.2f},{nr:.2f},{nt:.2f}')
    return f'*ImageableArea {key}:"{nl:.2f} {nb:.2f} {nr:.2f} {nt:.2f}"'

out = re.sub(r'\*ImageableArea (\S+?):\s*"([0-9.]+) ([0-9.]+) ([0-9.]+) ([0-9.]+)"',
             fix, src)
open(ppd, 'w').write(out)
print(f'updated {len(changed)} sizes, {len(missed)} unrecognised')
for c in changed: print('  ' + c)
if missed and '-v' in sys.argv:
    print('unrecognised (left alone):')
    for m in missed: print('  ' + m)
