# Maintenance command reference

Two vocabularies exist for this printer. One is ignored, one works.

## 1. IVEC (works) — what this repo uses

`servicetype="maintenance"`, jobID `00000002`, operation parameters before `<ivec:jobID>`.

| Operation | `<ivec:operation>` | parameters |
|---|---|---|
| Nozzle check | `TestPrint` | `<ivec:type>nozzle_check</ivec:type>` |
| Cleaning | `Cleaning` | `<ivec:inkgroup>all\|group1\|group2</ivec:inkgroup><ivec:type>regular</ivec:type>` |
| **Deep cleaning** | `Cleaning` | inkgroup + `<ivec:type>deep</ivec:type>` |
| **Ink flush / system cleaning** | `Cleaning` | inkgroup + `<ivec:type>choke</ivec:type>` |
| Roller cleaning | `RollerCleaning` | `<ivec:type>roller</ivec:type>` |
| Bottom plate cleaning | `RollerCleaning` | `<ivec:type>platen</ivec:type>` |
| Head alignment | `TestPrint` | `<ivec:type>half_auto_registration</ivec:type>` |
| Head alignment (other variants) | `TestPrint` | `manual_registration`, `regi_check` |
| Cancel a job | `CancelJob` | `servicetype` + jobID — see caveat below |
| Print head / power / status | `GetStatus`, `PowerOff`, `PowerOn` | `servicetype="print"` or `"device"` |

`inkgroup`: `all`, `group1` (black), `group2` (colour). Verified working: `regular`,
`deep` and `choke` for all three groups.

Measured durations on a G1010:

| Operation | Time |
|---|---|
| nozzle check | ~12 s |
| cleaning | ~15 s |
| deep cleaning | 2 m 51 s |
| ink flush | 8 m 48 s |
| roller / platen | seconds |

Anything that returns in under a few seconds did not happen.

**Caveat on `CancelJob`:** it is only delivered while the printer is in a normal job state.
Once a job is parked (`status=stopped`, or wedged by an unbalanced `ModeShift`), only a USB
port reset helps. See `tools/usbreset.py`.

---

## 2. BJL text commands (ignored by this firmware)

This is the vocabulary that Canon's older drivers, Gutenprint's `commandtocanon`, and
`canon-universal-driver`'s `bjl` maintenance style use — recovered from Canon's own
G1000-series macOS driver capability table
(`/Library/Printers/Canon/BJPrinter/Plugins/CIJUtility/CIJUtilityCommand.bundle/Contents/Resources/466CIJCommandInfo.ucmd`;
`466` comes from `*PCFileName: "CNIJ466.ppd"` and `cnb_4660.tbl`).

| Operation | BJL command |
|---|---|
| Cleaning — all / black / colour | `@CLEANING=1ALL` / `@CLEANING=1K` / `@CLEANING=1CMY` |
| Deep cleaning | `@CLEANING=2ALL` / `=2K` / `=2CMY` |
| System cleaning (ink flush) | `@CLEANING=4ALL` / `=4K` / `=4CMY` |
| Nozzle check | `@TESTPRINT=REGI1` (also `@TESTPRINT=REGI2`) |
| Head alignment, auto | `@TESTPRINT= REGI_HALFAUTO1` — note the space after `=` |
| Head alignment, manual | `@TESTPRINT=REGI1`, `@TESTPRINT=REGI2` |
| Store alignment values | `SETREGI2=1A`…`1M`, `SETREGI2=2N`…`2T` |
| Roller cleaning | `@ROLLERCLEANING=ROLLER` |
| Ink counter reset | `@INKCOUNTERRESET` |
| Ink detection toggle | `SETINKDETECT=` |
| Quiet-mode timer | `SETSILENTTIME=` |

Each is wrapped in Canon's BJL header:

```
1B 5B 4B 02 00 00 1F   "BJLSTART\n<command>\nBJLEND\n"
```

which in turn sits inside an IVEC job (Canon: `StartJob` → `VendorCmd ModeShift ijmode=1` →
BJL → `EndJob`, all with jobID `00000001`).

**The G1010 discards all of the above.** It is left here because it is the correct table for
the G1000 family on *other* firmwares, because it documents what Canon's Windows driver
does for these models, and because it is the source of the widely-copied recipes that do not
work.

Bottom-plate cleaning does not appear in this table — Canon delivers it as a pre-baked binary
payload (`CIJUtilityPlatenCleaning` selects a `PD*.utl` stream) rather than an `@` command.

---

## 3. Ink counters and ink level — what is and is not possible

* **Ink level is not readable.** This is a tank printer with a *dot counter*, not level
  sensors. There is no per-tank measurement to query on any driver, Windows included.
* `@INKCOUNTERRESET` / the driver's "Resets the Remaining Ink Level Count" reset that
  counter after a refill. **Only run it right after filling every tank to the upper line** —
  resetting out of sequence makes the estimate wrong and is how tanks get run dry.
* **Waste-ink absorber (`5B00` / `5B01`) is not part of this protocol.** It is a service-mode
  EEPROM write. Not attempted here; it is also the one part of this area with real bricking
  risk and murky legal standing.

---

## 4. Verifying a command really reached the printer

CUPS reports success for jobs the printer silently drops, so exit status proves nothing. Three
things that do work:

1. **Watch the status.** `tools/g1010.py status` while a job runs; the printer should go
   `idle → processing → idle`. A deep clean that takes 3 seconds did nothing.
2. **Look for `<ivec:maintenance_operation>`.** While running, `GetStatus` reports
   `<ivec:jobinfo jobID="00000002"><ivec:maintenance_operation>Cleaning</...>`.
3. **Capture what CUPS actually sends.** Add a throwaway backend that dumps stdin, point a
   test queue at it, and inspect:

Write the backend (CUPS runs backends as root, so it must be `0700`):

```sh
sudo tee /usr/lib/cups/backend/capture >/dev/null <<'EOF'
#!/bin/sh
mkdir -p /var/spool/cups-capture
F=/var/spool/cups-capture/$1-$(echo "${3:-job}" | tr -c 'A-Za-z0-9._-' '_').bin
if [ -n "$6" ]; then cp "$6" "$F"; else cat > "$F"; fi
exit 0
EOF
sudo chmod 700 /usr/lib/cups/backend/capture
sudo systemctl restart cups

sudo lpadmin -p CAPTURE_TEST -E -v capture:/ -P /etc/cups/ppd/YOUR_QUEUE.ppd
printf '#CUPS-COMMAND\ncom.canon.Cleaning deep all\n' > /tmp/c.utl
lp -d CAPTURE_TEST /tmp/c.utl && sudo ls -l /var/spool/cups-capture/

# inspect: should contain <ivec:operation>Cleaning</ivec:operation>
#            with <ivec:type>deep</ivec:type> and jobID 00000002
sudo tr -d '\000' < /var/spool/cups-capture/*.bin | grep -o '<ivec:[a-z]*>[^<]*</ivec:[a-z]*>'
```

Remember to `sudo lpadmin -x CAPTURE_TEST` and delete the backend afterwards — while it is
installed it shows up as a usable destination for anyone on the box.

This is how the CUPS integration in this repo was proven without a printer attached.
