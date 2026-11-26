#!/usr/bin/env python3
"""Add canon-ivec IVEC maintenance to a Gutenprint PPD.

The G1010 prints BJRaster3 (Gutenprint handles that) but speaks IVEC for
maintenance.  This keeps Gutenprint's working raster path and replaces the
missing command filter with canon-ivec's cmdtocanonivec.
"""
import sys, shutil, re

ppd = sys.argv[1]
src = open(ppd).read()
shutil.copy(ppd, ppd + '.orig-gutenprint')

# drop any existing command filter / cupsCommands we are replacing
lines = [l for l in src.splitlines()
         if not re.match(r'^\*cupsFilter:\s*"application/vnd\.cups-command', l)
         and not re.match(r'^\*cupsCommands:', l)]

block = '''
*% ---- canon-ivec IVEC maintenance (added; G1010 speaks IVEC for control) ----
*cupsFilter: "application/vnd.cups-command 0 cmdtocanonivec"
*cupsCommands: "Clean PrintSelfTestPage PrintAlignmentPage"
*cnivecProtocol: "1"
*cnivecMaintStyle: "ivec"
*cnivecMaintDateTime: "False"
*cnivecMaintHostEnv: "False"
*cnivecMaint Cleaning.regular: "all,group1,group2"
*cnivecMaint Cleaning.deep: "all,group1,group2"
*cnivecMaint Cleaning.choke: "all,group1,group2"
*cnivecMaint RollerCleaning.roller: ""
*cnivecMaint RollerCleaning.platen: ""
*cnivecMaint TestPrint.nozzle_check: ""
*cnivecMaint TestPrint.half_auto_registration: ""
*cnivecMaint TestPrint.manual_registration: ""
*cnivecMaint TestPrint.regi_check: ""
'''

# PPD requires *cupsFilter before the first *OpenUI; insert after the last cupsFilter
out, done = [], False
for l in lines:
    out.append(l)
for i in range(len(out) - 1, -1, -1):
    if out[i].startswith('*cupsFilter:'):
        out[i+1:i+1] = block.splitlines()
        done = True
        break
assert done, 'no *cupsFilter line found'
open(ppd, 'w').write('\n'.join(out) + '\n')
print('augmented', ppd)
