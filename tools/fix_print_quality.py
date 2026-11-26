#!/usr/bin/env python3
"""Add only the cupsPrintQuality ladder to the Gutenprint PPD.

Measured before: print-quality-supported = normal,high and print-quality=5
produced byte-identical output to the default, i.e. a macOS client could not
raise quality at all. After: draft/normal/high map to 300dpi / 600dpi /
600dpi-HIGH and all three differ.
"""
import sys
ppd = sys.argv[1]
lines = open(ppd).read().splitlines()
if any(l.startswith('*OpenUI *cupsPrintQuality') for l in lines):
    sys.exit('already present')
block = [
    '*% ---- explicit print quality ladder (CUPS had none; print-quality=5 was a no-op) ----',
    '*OpenUI *cupsPrintQuality/Print Quality: PickOne',
    '*OrderDependency: 100 AnySetup *cupsPrintQuality',
    '*DefaultcupsPrintQuality: Normal',
    '*cupsPrintQuality Draft/Draft (300x300, fastest): "<</HWResolution[300 300]/cupsCompression 3>>setpagedevice"',
    '*cupsPrintQuality Normal/Normal (600x600): "<</HWResolution[600 600]/cupsCompression 2>>setpagedevice"',
    '*cupsPrintQuality High/High (600x600 HIGH): "<</HWResolution[600 600]/cupsCompression 1>>setpagedevice"',
    '*CloseUI *cupsPrintQuality',
]
for i in range(len(lines) - 1, -1, -1):
    if lines[i].startswith('*OpenUI *PageSize'):
        lines[i:i] = block
        break
open(ppd, 'w').write('\n'.join(lines) + '\n')
print('cupsPrintQuality added')
