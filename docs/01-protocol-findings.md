# G1010 protocol findings

All of this was measured on a **Canon PIXMA G1010**, USB `04a9:183c`, firmware `VER:1.050`.

Method: read and write `/dev/usb/lp0` directly (see `tools/g1010.py` for the plumbing). The
printer answers **every** bulk-IN read with a complete `GetStatusResponse` document, so a
request/response loop is easy: write a command on the OUT endpoint, read status back. No
sniffing or firmware analysis was needed.

Endpoints: bulk OUT `0x01`, bulk IN `0x82`, both 512-byte packets, printer class, interface 0.

---

## Device ID

```
MFG:Canon;CMD:BJRaster3,IVEC;MDL:G1010 series;CLS:PRINTER;DES:Canon G1010 series;
VER:1.050;STA:30;PSE:<redacted>;CID:CA_BJR523_IJP;
```

`CMD:BJRaster3,IVEC` is the important part, and the two tokens mean different things.

---

## Finding 1 — legacy BJL maintenance commands are ignored

The classic Canon maintenance payload is plain text inside a BJL block:

```
1B 5B 4B 02 00 00 1F   "BJLSTART\n@CLEANING=1ALL\nBJLEND\n"
```

This is what Gutenprint's `commandtocanon` filter sends, and what
`canon-universal-driver` sends on models it classifies as `maint_style: "bjl"`.

**The G1010 ignores it.** Status stays `idle`, no lamps, no paper, no noise. Confirmed with
`@CLEANING=1ALL`, `@CLEANING=2ALL` and `@TESTPRINT=REGI1`, both through CUPS (`lp -o raw`)
and written straight to the device.

Do not trust "it exited 0" — CUPS happily reports success for a job the printer discarded.

---

## Finding 2 — maintenance is IVEC XML with jobID `00000002`

This works, and is what Canon's own `Command2CanonIJ` / `cmdtocanonij3` produce for this
generation of hardware.

```
StartJob    servicetype="maintenance"  jobID 00000002  bidi=0
TestPrint   servicetype="maintenance"  jobID 00000002  type=nozzle_check
EndJob      servicetype="maintenance"  jobID 00000002
```

Exact bytes for the nozzle check (870 bytes in total):

```xml
<?xml version="1.0" encoding="utf-8" ?><cmd xmlns:ivec="http://www.canon.com/ns/cmd/2008/07/common/"><ivec:contents><ivec:operation>StartJob</ivec:operation><ivec:param_set servicetype="maintenance"><ivec:jobID>00000002</ivec:jobID><ivec:bidi>0</ivec:bidi></ivec:param_set></ivec:contents></cmd>
<?xml version="1.0" encoding="utf-8"?><cmd xmlns:ivec="http://www.canon.com/ns/cmd/2008/07/common/"><ivec:contents><ivec:operation>TestPrint</ivec:operation><ivec:param_set servicetype="maintenance"><ivec:type>nozzle_check</ivec:type><ivec:jobID>00000002</ivec:jobID></ivec:param_set></ivec:contents></cmd>
<?xml version="1.0" encoding="utf-8" ?><cmd xmlns:ivec="http://www.canon.com/ns/cmd/2008/07/common/"><ivec:contents><ivec:operation>EndJob</ivec:operation><ivec:param_set servicetype="maintenance"><ivec:jobID>00000002</ivec:jobID></ivec:param_set></ivec:contents></cmd>
```

Notes, all verified:

* The first and third documents use `<?xml version="1.0" encoding="utf-8" ?>` (space before
  `?>`); the middle one has no space. This asymmetry is Canon's, and this printer is picky.
* Operation parameters (`<ivec:type>`, `<ivec:inkgroup>`) go **before** `<ivec:jobID>`.
* `vcn:` namespace, `forcepmdetection`, `host_environment` and `datetime` are **not**
  required for maintenance on this model.
* `jobID 00000001` with `servicetype="maintenance"` is **ignored**. It must be `00000002`.

Accepted, the printer goes `processing` and reports:

```xml
<ivec:status>processing</ivec:status>
<ivec:jobinfo jobID="00000002">
  <ivec:maintenance_operation>TestPrint</ivec:maintenance_operation>
  <ivec:jobprogress>processing</ivec:jobprogress>
</ivec:jobinfo>
```

`<ivec:maintenance_operation>` echoing back is the definitive "the printer understood and is
doing it" signal.

---

## Finding 3 — printing is BJRaster3 with jobID `00000001`, not PWG Raster

`canon-universal-driver` renders pages as PWG Raster and sends them as
`SendData format="PWGRaster"`. On this printer, with `jobID 00000002`, the whole job is
dropped.

Switching to `jobID 00000001` gets the `StartJob` accepted (status goes `processing`), but
the full job still does nothing:

```
StartJob   jid=00000001
SetConfiguration  papersize=iso_a4_210x297mm papertype=stationery ...
VendorCmd SetPageConfiguration nextpage=OFF
SendData   format=PWGRaster datasize=691228
EndJob     jid=00000001
```

Status never leaves `idle`. Meanwhile **Gutenprint prints fine**, and Gutenprint emits
`BJRaster3` — the other token in `CMD:BJRaster3,IVEC`.

The consistent reading, which also matches the templates found in Canon's own binary:

* print data must be **BJRaster3**, sent inside a BJL block reached via
  `VendorCmd ModeShift ijmode=1` (Canon also sends a BJL `SetTime` clock job first), all
  wrapped in an IVEC envelope with jobID `00000001`;
* IVEC alone carries control and maintenance (jobID `00000002`).

Evidence from Canon's `Command2CanonIJ` (G1000-series macOS driver), where every print
template hardcodes `00000001`:

```xml
<ivec:operation>StartJob</ivec:operation><ivec:param_set servicetype="%s">
  <ivec:jobID>00000001</ivec:jobID><ivec:bidi>%s</ivec:bidi>
```

...while the maintenance capability table (`466CIJCommandInfo.ucmd`) is a separate mechanism
entirely.

**Practical consequence:** do not try to print through `canon-universal-driver` on this
model. Keep Gutenprint for raster and use IVEC only for maintenance.

---

## Finding 4 — `ModeShift ijmode=1` without a matching exit wedges the printer

Sending `VendorCmd ModeShift ijmode=1`, the BJL block, and then `EndJob` leaves the printer
permanently `processing`:

```xml
<ivec:status>processing</ivec:status>
<ivec:status_detail/>
<ivec:jobstatus><ivec:jobID>00000001</ivec:jobID>
  <ivec:jobprogress>processing</ivec:jobprogress></ivec:jobstatus>
```

`CancelJob` is not delivered — the printer answers `GetStatusResponse` but keeps the job.
Sending `ModeShift ijmode=2` or `0`, or more `EndJob`s, does not clear it once it has parked.

Recovery requires a **USB port reset**:

```
echo -n 1-2:1.0 > /sys/bus/usb/drivers/usblp/unbind
ioctl(/dev/bus/usb/BBB/DDD, USBDEVFS_RESET)      # 0x5514
echo -n 1-2:1.0 > /sys/bus/usb/drivers/usblp/bind
```

`tools/usbreset.py` does this. Canon's own driver pairs the two shifts
(`cijJobManagerModeShift_1`, `cijJobManagerModeShift_2`), which is the hint that a shift back
is required. `patches/0001-leave-bjl-control-mode.patch` adds it to
`canon-universal-driver`.

---

## Finding 5 — status / error codes

The printer answers every bulk-IN read with a full `GetStatusResponse`; it never pushes.
Poll about once a second.

| Element | Values seen |
|---|---|
| `ivec:status` | `idle`, `processing`, `stopped` |
| `ivec:status_detail` | empty, `AttentionRequired` |
| `ivec:current_support_code` | `5200`, empty |
| `ivec:jobstatus` | `jobID` + `jobprogress` |

Support code `5200` was observed as soon as a maintenance job started on a machine whose ink
system needed attention: `status=stopped`, `status_detail=AttentionRequired`. Canon
documents 5200 as "printer error / ink system" (8 alternate alarm/power flashes, LCD code
`P08`), fixed by: check/refill ink → power off → unplug → power on → **Cleaning** → **Ink
Flush**. `CancelJob` does not clear it; the power cycle does.

The G1010 manual's flash-count table, useful when the printer has no computer attached:

| Alternate flashes | Support code |
|---|---|
| 2 | 5100 |
| 3 | 6000 |
| 5 | 5700 |
| 6 | 5400 |
| 7 | 5B00 / 5B01 (ink absorber) |
| 8 | 5200 / 5205 / 5206 |
| 9 | 6800 / 6801 |
| 10 | B202–B205 (needs repair) |

---

## Why `canon-universal-driver` gets this model wrong

It classifies a model as `maint_style: "bjl"` when the PPD references `cmdtocanonij2`, and
sets `protocol: 1`. For the G1000 family that produces a profile that sends BJL maintenance
(ignored) and PWG-Raster prints (dropped). The profile in `data/g1010-model.json` fixes the
maintenance half:

```
protocol      1     (print framing: jobID 00000001; irrelevant here since we don't print)
maint_style   ivec  → ivec_maintenance(), which hardcodes jobID 00000002
datetime      false
maint_datetime/hostenv  false
```

Printing through that driver still will not work, for the BJRaster3 reason above.
