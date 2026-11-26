# Canon PIXMA G1010 (G1000 series) — Linux maintenance + CUPS notes

Everything here was worked out on a real **PIXMA G1010** (`04a9:183c`) attached to a Linux
CUPS server, by talking to the printer directly on `/dev/usb/lp0` and reading its own
IEEE-1284 device ID.

The short version:

| Thing | Status on Linux before | Status now |
|---|---|---|
| Printing | works via Gutenprint | works via Gutenprint (unchanged) |
| Nozzle check | nothing | works |
| Cleaning | nothing | works |
| **Deep cleaning** | nothing (Windows-only) | works |
| **Ink flush / system cleaning** | nothing (Windows-only) | works |
| Print head alignment | nothing | works |
| Roller / bottom-plate cleaning | nothing | works |
| Ink counter reset | nothing | works, but read the warning below |
| Status / error codes | nothing | works (bidirectional) |
| Cancel a job on the printer | broken (stock CUPS usb backend) | not solved here |

The printer is fully capable of all of this — Canon's own Windows/ macOS drivers expose it.
On Linux, Gutenprint drives the raster side but ships **no command filter at all**, so every
maintenance button in CUPS silently does nothing. That's the gap this repo fills.

---

## What's actually going on (see `docs/`)

The G1010 reports:

```
MFG:Canon;CMD:BJRaster3,IVEC;MDL:G1010 series;CLS:PRINTER;DES:Canon G1010 series;
VER:1.050;STA:30;PSE:<redacted>;CID:CA_BJR523_IJP;
```

`CMD:BJRaster3,IVEC` turns out to mean two **separate** things:

* **Printing** is `BJRaster3`, not PWG Raster. The page data goes inside a legacy BJL block
  reached with `VendorCmd ModeShift ijmode=1`, wrapped in an IVEC envelope using
  **jobID `00000001`**. Sending PWG Raster in `SendData` is accepted and then silently
  discarded — the printer never even leaves `idle`.
* **Maintenance, status and control** are pure IVEC XML using **jobID `00000002`**.

The legacy `@CLEANING=1ALL` / `@TESTPRINT=REGI1` text commands that Gutenprint's
`commandtocanon` and several other projects send are **ignored entirely** by this firmware.

That single fact explains why every "Canon cleaning from Linux" recipe on the internet does
nothing on a G1010.

Full detail: [`docs/01-protocol-findings.md`](docs/01-protocol-findings.md) ·
[`docs/02-maintenance-commands.md`](docs/02-maintenance-commands.md) ·
[`docs/03-cups-integration.md`](docs/03-cups-integration.md)

---

## Quick start: get the maintenance suite working

### Option A — one queue, Gutenprint for printing, IVEC for maintenance (recommended)

Keep the queue you already have and give it a working command filter:

```sh
sudo python3 tools/augment_gutenprint_ppd.py /etc/cups/ppd/YOUR_QUEUE.ppd
sudo systemctl restart cups
```

The script backs the PPD up to `.orig-gutenprint`, adds
`*cupsFilter: "application/vnd.cups-command 0 cmdtocanonivec"` plus the `*cnivecMaint*`
capability keys, and leaves the raster path untouched. You need
[`canon-universal-driver`](https://github.com/noble6/canon-universal-driver) built and
installed for the `cmdtocanonivec` filter.

Then, with `canonctl` from that project:

```sh
canonctl nozzle    YOUR_QUEUE     # nozzle check
canonctl clean     YOUR_QUEUE     # cleaning
canonctl deep-clean YOUR_QUEUE    # deep cleaning
canonctl flush     YOUR_QUEUE     # ink flush / system cleaning (~9 min, uses a lot of ink)
canonctl align     YOUR_QUEUE     # print head alignment
canonctl roller    YOUR_QUEUE     # paper feed rollers
canonctl platen    YOUR_QUEUE     # bottom plate
```

`canonctl` will warn *"does not use the IVEC open driver; the command may be ignored"*.
Ignore the warning — it checks the device URI, and on this printer the IVEC command path
works perfectly over the stock `usb` backend.

### Option B — no CUPS, direct to the device

`tools/g1010.py` talks to `/dev/usb/lp0` itself, needs no driver, and reports status while
it runs:

```sh
sudo g1010 status
sudo g1010 nozzle | clean | deep-clean | align | roller
sudo g1010 clean black          # per ink group: black | color | all
sudo g1010 flush --yes          # ink flush, ~9 min
```

### Option C — canonctl's own queue

`tools/make_profile.py` + `data/g1010-model.json` add a real `G1010 series` profile to
`canon-universal-driver`. Note that the IVEC print path **does not work on this model**
(`rastertocanonivec` emits PWG Raster, which the G1010 drops) — so use the queue only for
maintenance, or prefer Option A.

---

## Measured behaviour

Times and states observed on the hardware, useful for telling "working" from "silently
ignored":

| Operation | IVEC payload | Wall time |
|---|---|---|
| Nozzle check | `TestPrint` / `nozzle_check` | ~12 s |
| Cleaning | `Cleaning` / `regular` / `all` | ~15 s |
| Deep cleaning | `Cleaning` / `deep` / `all` | **2 m 51 s** |
| Ink flush (system cleaning) | `Cleaning` / `choke` / `all` | **8 m 48 s** |
| Roller cleaning | `RollerCleaning` / `roller` | seconds |

If a "deep clean" returns in under a few seconds, nothing happened.

---

## Warnings

* **`reset-ink-counter`** — only run this immediately after filling every tank to the upper
  line. Resetting the dot counter out of sequence makes the remaining-ink estimate wrong,
  which is how people run a tank dry and destroy the print head.
* **Ink flush** consumes a very large amount of ink. Canon's own manual warns it can cause a
  failure if the tanks are not full. Check the tanks first.
* Nothing here bypasses the waste-ink absorber counter (`5B00`). That is a service-mode
  EEPROM write, separate from this protocol, and not attempted here.

---

## Recovering a wedged printer

If a job is interrupted mid-way the printer can sit in `processing` forever, and `CancelJob`
is not delivered either. The only recovery is a USB port reset:

```sh
sudo python3 tools/usbreset.py       # unbind usblp, USBDEVFS_RESET, rebind
```

This resets the USB port — equivalent to replugging the cable. It is safe.

Known cause: sending `VendorCmd ModeShift ijmode=1` and never shifting back out. Both
Gutenprint-era recipes and `canon-universal-driver`'s BJL path do this.

---

## Test page

`tools/testpage.py` generates a PostScript page for comparing drivers or checking a head:
fine-text ladder (4-11 pt), hairlines 0.1-1.0 pt, 21-step greyscale, CMY ramps, solid
density patches and a 0.5 mm grid.

```sh
python3 tools/testpage.py > /tmp/q.ps
lp -d YOUR_QUEUE -o PageSize=A4 /tmp/q.ps
```

---

## Supported models?

Only the **G1010** is confirmed. It almost certainly applies to the rest of the family that
reports `CID:CA_BJR5xx_IJP` and `CMD:BJRaster3,IVEC` — G1000, G1100, G1200, G2000, G2010,
G3000, G4000 and regional variants — because they share the print engine and Canon ships one
driver for the whole group (`CNIJ466.ppd`, db `cnb_4660.tbl`, capability table
`466CIJCommandInfo.ucmd`).

If you try it on another model, `sudo g1010 status` first: `status=idle` with a clean
`GetStatusResponse` means the control channel works.

## Credits

* [`canon-universal-driver`](https://github.com/noble6/canon-universal-driver) — the IVEC
  protocol write-up and the `cmdtocanonivec` filter used here (GPL-3.0-or-later).
* Gutenprint — the only thing on Linux that renders this printer's raster format.

## Licence

MIT for everything in this repo, except `patches/`, which is GPL-3.0-or-later as it modifies
`canon-universal-driver`.

Not affiliated with or endorsed by Canon Inc. "Canon" and "PIXMA" are trademarks of Canon
Inc., used only to say which printers this works with.
