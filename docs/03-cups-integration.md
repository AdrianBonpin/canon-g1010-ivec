# Wiring the maintenance suite into CUPS

## The problem in one line

Gutenprint's PPD for this printer contains:

```
*cupsFilter: "application/vnd.cups-raster 100 rastertogutenprint.5.3"
```

...and **no `application/vnd.cups-command` filter at all**. So when you press *Clean Print
Heads* in the CUPS web UI, or `lp` a `#CUPS-COMMAND` file, there is nothing to handle
`application/vnd.cups-command`. The job is accepted, does nothing, and disappears.

That is the whole reason the maintenance suite "isn't supported" on Linux. It was never
wired up — it is not a protocol problem. Gutenprint only ever implemented the raster side
for Canon, and `commandtocanon` (when present) sends BJL text that this firmware ignores.

## The fix: keep Gutenprint, add canon-ivec's command filter

The printer needs different things for different jobs, and one PPD can do both:

| Job type | MIME type | Filter | Why |
|---|---|---|---|
| printing | `application/vnd.cups-raster` | `rastertogutenprint.5.3` | only Gutenprint emits BJRaster3 |
| maintenance | `application/vnd.cups-command` | `cmdtocanonivec` | only IVEC reaches the firmware |

`tools/augment_gutenprint_ppd.py` edits the existing PPD in place:

```sh
sudo python3 tools/augment_gutenprint_ppd.py /etc/cups/ppd/YOUR_QUEUE.ppd
sudo systemctl restart cups
```

It backs up to `.orig-gutenprint` and adds:

```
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
```

Requirements: `canon-universal-driver` built and installed, so that
`/usr/lib/cups/filter/cmdtocanonivec` exists.

```sh
git clone https://github.com/noble6/canon-universal-driver
cd canon-universal-driver
# on Debian/Ubuntu you need these before `make` will link:
#   build-essential libcups2-dev libusb-1.0-0-dev cups cups-filters ghostscript
# and pkg-config, or pass the flags by hand:
make CFLAGS="-O2 -g -Wall -Wextra -Wno-format-truncation -I/usr/include/libusb-1.0" \
     LDLIBS="-lcups -lusb-1.0"
sudo make install CFLAGS="-O2 -I/usr/include/libusb-1.0" LDLIBS="-lcups -lusb-1.0"
```

(Without `pkg-config` installed the Makefile silently links nothing, and you get
`undefined reference to cupsGetOption` etc.)

## What the filter is fed

`cmdtocanonivec` reads CUPS command files: one command per line, after a `#CUPS-COMMAND`
header. Standard CUPS commands map to IVEC as follows:

| Command file line | IVEC emitted |
|---|---|
| `Clean` / `Clean all` | `Cleaning` / `regular` / `all` |
| `PrintSelfTestPage` | `TestPrint` / `nozzle_check` |
| `PrintAlignmentPage` | `TestPrint` / `half_auto_registration` |
| `com.canon.Cleaning regular all` | `Cleaning` / `regular` / `all` |
| `com.canon.Cleaning deep all` | `Cleaning` / `deep` / `all` |
| `com.canon.Cleaning choke all` | `Cleaning` / `choke` / `all` |
| `com.canon.Cleaning deep group1` | `Cleaning` / `deep` / `group1` (black) |
| `com.canon.RollerCleaning roller` | `RollerCleaning` / `roller` |
| `com.canon.RollerCleaning platen` | `RollerCleaning` / `platen` |
| anything not in the capability list | rejected, exit 1 |

All of them come out with `servicetype="maintenance"` and jobID `00000002`, which is what
this printer requires.

From the shell:

```sh
printf '#CUPS-COMMAND\ncom.canon.Cleaning deep all\n' > /tmp/deep.utl
lp -d YOUR_QUEUE /tmp/deep.utl
```

`canonctl` from `canon-universal-driver` wraps exactly this. It prints a warning —
*"does not use the IVEC open driver; the command may be ignored"* — because it inspects the
device URI scheme. On this printer the standard `usb://` queue is what you want, so the
warning is a false positive and can be ignored.

## Why not use the IVEC queue for printing too?

Because it cannot print on this model. `canon-universal-driver` renders PWG Raster; the
G1010 wants BJRaster3 and silently drops PWG. Verified: the queue reports success, the
printer never leaves `idle`, no page appears. See
[`01-protocol-findings.md`](01-protocol-findings.md) finding 3.

## Better defaults

Gutenprint's default `StpColorCorrection` is `None`. For accuracy:

```sh
sudo lpadmin -p YOUR_QUEUE -o StpColorCorrection=Accurate
```

Worth knowing while tuning:

| Option | Values | Note |
|---|---|---|
| `StpColorCorrection` | `None`, `Accurate`, `Bright`, `Hue`, … | `Accurate` = colourimetric, best default |
| `StpiShrinkOutput` | `Shrink`, `Crop`, `Expand` | keep `Shrink` so nothing is clipped |
| `StpColorPrecision` | `Normal`, `Best` | `Normal` is 8 bits/colour; the printer dithered at 600dpi anyway |
| `StpFullBleed` | `False`, `True` | borderless, needs a borderless page size |
| `MediaType` | Plain, Photo Plus Glossy II, … | **this one matters most for ink density** |
| `Resolution` | `Automatic`, `600dpi HIGH`, `…PHOTO HIGHEST…` | the `PHOTO` modes are the photo-print modes |

## If you drive the printer from a Mac over IPP

A macOS queue pointing at this CUPS server should use **IPP Everywhere**, not a Generic
PostScript PPD — otherwise the Mac rasterises to PostScript with a generic driver and the
server has to convert again, and the Mac's print dialog gets none of the real media or
quality options.

```sh
# on the Mac
lpadmin -p Canon_G1010 -E \
  -v ipp://SERVER:631/printers/YOUR_QUEUE \
  -m everywhere
```

Check with `lpoptions -p Canon_G1010` — `printer-make-and-model` should show the Canon model,
not `Generic PostScript Printer`.

### Gotcha: CUPS 2.4 rejects your hostname (bare `400 Bad Request`)

If `lpadmin -m everywhere` against the server fails with:

```
lpadmin: Unable to query printer: Bad Request
```

...and the server's `/var/log/cups/error_log` says:

```
E [...] [Client N] Request from "10.x.y.z" using invalid Host: field "server.example:631".
```

...the cause is CUPS 2.4+ validating the HTTP `Host:` header. If the name the client used
(hostname, mDNS `.local`, Tailscale MagicDNS name, IP) is not listed as the server's own name,
cupsd answers **400** to everything, including `Get-Printer-Attributes`. Discovery still works,
so the printer looks present but every request fails — and clients report it as the printer
being offline.

Fix, in `/etc/cups/cupsd.conf`:

```
Port 631
ServerAlias *
```

then `sudo systemctl restart cups`. Verify from the client:

```sh
ipptool -tv ipp://SERVER:631/printers/YOUR_QUEUE get-printer-attributes.test | head -3
# expect: [PASS]  status-code = successful-ok
```

Listing individual names also works (`ServerAlias server server.local server.ts.net`), but on a
Tailscale/LAN print server `*` is usually what you want.

### Verified working configuration

Tested end to end: macOS client → CUPS server → Gutenprint → G1010.

Server (`/etc/cups/cupsd.conf`):

```
Port 631
ServerAlias *
Browsing On
BrowseLocalProtocols dnssd
```

Server queue (Gutenprint PPD, raster left alone, IVEC bolted on by
`tools/augment_gutenprint_ppd.py`):

```
*cupsFilter:          "application/vnd.cups-raster 100 rastertogutenprint.5.3"
*cupsFilter:          "application/vnd.cups-command 0 cmdtocanonivec"
*cupsCommands:        "Clean PrintSelfTestPage PrintAlignmentPage"
*DefaultStpColorCorrection: Accurate
```

Client (macOS), driverless:

```sh
sudo lpadmin -p Canon_G1010 -E \
  -v ipp://SERVER:631/printers/YOUR_QUEUE \
  -m everywhere
```

Resulting client PPD is `ippeve.ppd`, i.e. generated from the server's IPP
attributes, with `application/pdf ... 0 -` passthrough. The Mac sends PDF and the
server does all the rendering — which is what you want, because Gutenprint on the
server is the only thing that can produce this printer's raster format.

**Use IPP option names on an everywhere queue.** `-o PageSize=A4` silently does
nothing; it is `-o media=iso_a4_210x297mm`, `-o media=na_legal_8.5x14in`,
`-o media=na_index-4x6_4x6in`. Same for
`-o print-quality=5` (High) and `-o print-color-mode=monochrome`.

Note that an everywhere client gets no maintenance commands — there is no PPD to carry
`*cupsCommands`. Run maintenance on the server (`canonctl <cmd> QUEUE` or `sudo g1010 <cmd>`);
it is the server's queue that owns the printer.

## Gutenprint declares the whole sheet printable (and it isn't)

Gutenprint's PPD for this printer gives **93 of 96** page sizes an
`*ImageableArea` of `0 0 <width> <height>` — it claims the printer can put ink
on the very edge of every sheet.

It cannot. Canon's own PPD gives A4 an imageable box of
`9.64 14.17 585.64 833.39` (3.4 mm sides, 5 mm bottom, 3 mm top), and Legal
`18.14 14.17 594.14 999.50`. So CUPS believes there is nothing to avoid: it never
shrinks content to fit, and anything within ~3–5 mm of the edge is silently clipped
by the printer. This shows up as lost footers, cut-off borders, and photos with an
uneven white edge that varies between jobs.

`tools/fix_gutenprint_margins.py` replaces those boxes with Canon's real ones,
matched by sheet dimensions, and applies the PPD's own `*HWMargins` insets
(`9.64 14.17 9.64 8.50`) to sizes Canon does not list:

```sh
sudo python3 tools/fix_gutenprint_margins.py \
    /etc/cups/ppd/YOUR_QUEUE.ppd data/g1010-tables.json
sudo systemctl restart cups
```

It backs up to `.orig-v2`. **Watch the regex**: 56 of the 96 PPD page sizes have
labels containing spaces (`CD - 5 inch`, `B5 ISO`), so a `(\S+?)` key pattern
silently skips them and they stay zero-margin — which is exactly the bug that
keeps macOS generating phantom `.Borderless` options. Match `(\S+?)/([^:]*):`.
The CD/DVD sizes are deliberately left at zero margins; printable discs really are
edge-to-edge. Confirm from a client with
`ipptool ... get-printer-attributes.test | grep media-col-database` — A4 should
report `media-left-margin=340 media-bottom-margin=500 media-right-margin=330
media-top-margin=304` (hundredths of a millimetre).

With real margins in place and `StpiShrinkOutput=Shrink` (the default) CUPS now
scales content down to fit instead of letting the printer clip it.

## Print quality was a no-op from network clients

Measured on the stock Gutenprint PPD, capturing what CUPS actually spooled for an
A5 page:

| Job option | Spooled output |
|---|---|
| *(default)* | 466 KB |
| `print-quality=3` (draft) | **116 KB** — worked |
| `print-quality=4` (normal) | 466 KB — worked |
| `print-quality=5` (**high**) | 466 KB — **identical to normal, did nothing** |
| `Resolution=300dpi` | 117 KB — worked |
| `Resolution=603x600dpi` (photo) | **1,424 KB** — worked |

The Gutenprint PPD contains no `*cupsPrintQuality` option, so CUPS synthesises
`print-quality-supported = normal,high` and only "draft" happens to resolve. A
macOS/iOS client, which exposes nothing but that enum, therefore has no working
way to raise quality — "High" is decorative.

`tools/fix_print_quality.py` adds the ladder explicitly:

```
*OpenUI *cupsPrintQuality/Print Quality: PickOne
*OrderDependency: 100 AnySetup *cupsPrintQuality
*DefaultcupsPrintQuality: Normal
*cupsPrintQuality Draft/Draft (300x300, fastest): "<</HWResolution[300 300]/cupsCompression 3>>setpagedevice"
*cupsPrintQuality Normal/Normal (600x600): "<</HWResolution[600 600]/cupsCompression 2>>setpagedevice"
*cupsPrintQuality High/High (600x600 HIGH): "<</HWResolution[600 600]/cupsCompression 1>>setpagedevice"
```

```sh
sudo python3 tools/fix_print_quality.py /etc/cups/ppd/YOUR_QUEUE.ppd
sudo systemctl restart cups
```

Before: `print-quality-supported = normal,high`, high a no-op.
After: `draft,normal,high`, output 115 KB / 466 KB / 672 KB — all three distinct.

Clients must regenerate their queue (`lpadmin -x` then re-add with `-m everywhere`)
to pick up the new enum.

Note the Gutenprint `Resolution` option still exposes the real print modes, including
the photo ones (`603x600dpi` = "PHOTO HIGHEST", 3x the data), and is honoured. On an
IPP Everywhere client that surfaces as `printer-resolution`.

## Borderless: not real on this model, and a trap

macOS invents `<size>.Borderless` page sizes for any media the printer reports as
zero-margin, and the Gutenprint PPD is a factory for that (see the margin section).
Picking one sends a page-size name the server does not have, so CUPS falls back to
the **first** page size in the PPD — measured: `PageSize=A5.Borderless` produced
letter-sized output (879 KB vs 467 KB for real A5). On A5 paper that looks like
huge uneven padding and clipped content.

Do not try to fix this by adding `.Borderless` aliases to the PPD: CUPS does not
honour them as page sizes, and the request still falls back.

The fix is to make the margins real (which stops the phantom options being offered
at all) and to regenerate the client queue. Genuine borderless would need
`StpFullBleed=True` plus per-size overspray calibration that Gutenprint does not
have for this model.

## macOS shows no Print Quality option and it is a labelling problem

After adding `cupsPrintQuality`, the server correctly advertises
`print-quality-supported = draft,normal,high`, and from macOS:

```sh
lp -d Canon_G1010 -o print-quality=3 file.pdf   # 115 KB of raster
lp -d Canon_G1010 -o print-quality=5 file.pdf   # 672 KB of raster
```

...both work. But the print dialog still shows no Quality control, because CUPS on
macOS generates the `-m everywhere` PPD **without display labels**:

```
*OpenUI *PageSize:            PickOne      <- macOS has nothing to draw
*OpenUI *MediaType:           PickOne
*OpenUI *cupsPrintQuality:    PickOne
```

Apple's own AirPrint PPDs carry them (`*OpenUI *cupsPrintQuality/Quality:`), and a
PPD option with no `/Label` is invisible in the macOS print dialog even though it is
valid and functional.

`tools/canon-mac-labels` adds the labels to the client PPD and restarts cupsd:

```sh
sudo tools/canon-mac-labels Canon_G1010
```

Re-run it after every `lpadmin -x` + `-m everywhere`, since that regenerates the PPD
without labels again. Backs up to `.orig-labels`.

If the pane still does not appear, the per-job route always works:

```sh
lp -d Canon_G1010 -o print-quality=5 file.pdf        # 3=draft 4=normal 5=high
lp -d Canon_G1010 -o printer-resolution=603x600dpi   # the Gutenprint photo mode
```
