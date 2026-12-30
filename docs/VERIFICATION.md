# ExpertRF 5.2.0 � Independent remote operation

The regression suite exercises browser API and raw TCP Display commands on simulated 15T and 10T connections. It checks 75- and 76-byte status, model-specific key permissions, stale status, paired mode restrictions and rejection of remote Taurus wake. No physical Taurus or SmartSDR hardware test is claimed.

## Earlier results

### AmpSuite 5.1.1 · Taurus serial and LAN status

The previous parser rejected checksum-valid 76-byte `15T` and `10T` replies. The regression tests reproduced this with simulated packets. The new parser allows one comma at offset 73, after the two checksum bytes at offsets 71 and 72. It checks the same 67-byte payload, sum and CR/LF in both sizes. The unknown `10K` variant remains restricted.

| Amplifier | Identifier | Accepted status bytes | v5.1.1 evidence |
| --- | --- | --- | --- |
| 1.5K Taurus | `15T` | 75, 76 | Simulated status and dashboard |
| 1.0K Taurus | `10T` | 75, 76 | Simulated status and dashboard, restricted controls |
| 1.3K-FA | `13K` | 75, 76 | Three recorded replies and simulation |
| 1.5K-FA | `15K` | 75, 76 | One recorded reply and simulation |
| 2K-FA | `20K` | 75, 76 | 153 recorded replies and simulation |
| Original 1K-FA | `0x80`, `0xA0`, `0xA1` | 35 | Simulated binary RS-232 |
| Unconfirmed identity | `10K` | 75 | Simulated, monitor-only |

- The public matrix covers 14 formats, 921 two-part splits, 935 truncations and 7,480 single-bit changes. Both Taurus IDs are checked with warning and alarm fields, TX restrictions, simulated wake verification and dashboard disconnects.
- The transport tests use local TCP on every platform and virtual serial port pairs where the operating system provides `openpty`. They send no commands to physical devices.
- All 228 tests passed locally with the desktop displayed, including the 40-file PK1–PK5 collection and three early repair samples. Public builds omit the private data. Eleven tests require those files.
- A separate local replay checked 157 recorded FA replies including repeated samples, each at all 75 split points. All 11,775 replays passed. The recorded 2K-FA LCD reply decoded at all 370 split points.

Physical Taurus and original 1K-FA verification is still outstanding. In particular, an actual 76-byte Taurus report has yet to confirm the simulated format. To check the connection, compare Standby/RX, model and warning fields with the amplifier. If a reply is rejected, export the status report from Settings. No RF transmission is needed.

The results below describe earlier versions.

# AmpSuite 5.1 · Performance and native packages

The v5.1 performance development build received a checksum-valid 76-byte reply from M9XDT’s physical 2K-FA on Windows in Operate/RX, with a 21.9 ms host status exchange and no warnings or alarms. This is one RX sample, not a sustained-throughput or TX validation. Faster TX cadence is covered by deterministic scheduling tests; physical macOS/Linux USB and other-model performance remain to be verified. Native CI runs full public tests and a packaged startup check for each release target.

# AmpSuite 5.0.8 · Connection verification

**v5.0.8:** standalone physical USB wake validated on M9XDT's 2K-FA, COM19 at 115200 baud, 29 December 2026; exact 76-byte status capture replayed in automated tests. Cross-model v5.0.8 patch verifies matching synthetic status for 13K, 15K, 20K, 15T and 10T; Taurus pulse remains experimental. Integrated app wake uses explicit confirmation, exclusive ownership and fresh matching status; integrated physical testing remains pending. See [REMOTE_POWER.md](REMOTE_POWER.md).

## Status replies

The USB/serial and LAN readers send `55 55 55 01 90 90`. The modern reply has a four-byte header, 67 payload bytes, a two-byte little-endian sum and CR/LF. In the 76-byte variant a comma follows both checksum bytes. A carriage return inside the checksum is data. The original 1K-FA has a separate binary reader and uses `55 55 55 01 81 81` for an explicit status poll.

| Amplifier | Identifier | Accepted status length | Evidence for this build |
| --- | --- | --- | --- |
| 1.3K-FA | `13K` | 75 or 76 | Three recorded 76-byte replies and simulation |
| 1.5K-FA | `15K` | 75 or 76 | One recorded 76-byte reply, dashboard replay and simulation |
| 2K-FA | `20K` | 75 or 76 | 152 recorded 76-byte replies including eight TX samples, plus simulation |
| 1.5K-Taurus | `15T` | 75 | Simulation only |
| 1.0K-Taurus | `10T` | 75 | Simulation only, existing control restrictions retained |
| Unconfirmed identity | `10K` | 75 | Simulation only, monitor-only |
| Original 1K-FA | `0x80`, `0xA0`, `0xA1` | 35 | Simulated RS-232, one session per revision |

The table records what this build accepts. No hardware test established whether a Taurus can send a 76-byte reply. Such replies stay rejected pending a capture.

## Results and limits

- The reported 1.5K-FA reply failed on v5.0.6 despite a matching `0x0D3C` checksum. Replaying it through the updated Connect button and polling loop showed 1.5K-FA, Standby, RX and N / N. The report preserved the exact packet. Disconnect cleared the status and disabled Operate.
- The public matrix checks 771 two-part splits, 783 truncated lengths and 6,264 single-bit corruptions across nine modern formats and three original 1K-FA revisions. It also checks invalid fields with recomputed checksums, unknown IDs, TX restrictions and alarm handling.
- A separate local replay used 156 recorded status samples, including repeated readings, at all 75 split points each. All 11,700 replays preserved the expected results. A recorded 371-byte 2K-FA LCD frame also decoded at every split. The serial tests used virtual port pairs and the LAN tests used a local TCP listener. No physical device was connected.
- Local package tests used 39 input files across PK1 through PK5 (8, 15, 8, 7 and 1 respectively). They checked byte-for-byte rebuilds and saving and reopening temporary copies. The files remain private. These tests do not demonstrate live serial compatibility.

To reproduce the public checks, run `python -m unittest discover -v` on a desktop with the build dependencies installed, followed by `python spe_firmware_editor.py --gui-smoke-test`. Tests requiring private packages skip without the local fixture directories. The smoke test checks navigation, recognition metadata, startup and the packaged window icon.

A physical retest should compare the model, mode, RX state and status diagnostics with the amplifier in Standby. Record the firmware revision and export a status report if parsing fails. No transmit test is required to check this connection fix.

---

# AmpSuite 4.8.3 · Verification

## Five-meter dashboard

Synthetic 2K-FA status frames supply different SWR values at the tuner and antenna. Tests verify that only the ATU measurement reaches the dashboard, including when the antenna field is blank or zero. A missing ATU reading stays unavailable even if the antenna field contains a number. The tests also check the position and width of the RF meter, scale endpoints, colour assignments, peak history, the three lower instruments and the return to RX in both layouts.

## LCD backlight

The [SPE programmer’s guide, pages 5–9](https://www.spetlc.com/images/download/SPE_Application_Programmers_Guide.pdf#page=7) specifies 0x82 for the LCD backlight on command and 0x83 for off. A matching acknowledgement indicates receipt. The status fields do not include the physical light level.

Tests use a simulated 2K-FA with fragmented replies. They check the exact bytes sent in RX, operation with the viewer open, blocking during TX, duplicate clicks, no reply, a mismatched echo, corrupt status, a short write and the viewer shortcut. The real brightness change has not been verified on hardware.

The following hardware reports and six-meter rendering measurements relate to earlier builds.

# AmpSuite 4.8.2 · Verification

## Front-panel TUNE on the 2K-FA

On 22 December 2026 a 2K-FA operator confirmed that the dashboard TUNE control worked on a conventional antenna after the fix in the final preview. Earlier builds blocked TUNE locally when the amplifier reported a tunable antenna. The release asks for confirmation on each use in this case and leaves the antenna assignment intact.

Tests simulate a 2K-FA in Operate and RX on a clear path with the tunable flag set, checking cancellation, one verified change to Standby, one TUNE request, lamp on and off, acknowledgement without a light, and blocking during TX, SET, warnings, alarms, and changes of antenna. A status transition from t to a on the same path is accepted on entry to Standby. The normal function remains separate from bypass.

The 2K-FA key is 0x09 in the SPE programmer’s guide and in the normal TUNE action in the [manufacturer’s Term 2K package](https://www.spetlc.com/en/download-2kfa-uk.html). The app keeps the documented three-byte sync used by its other keys. The display reply uses the active-low TUNE indicator, bit 0x40 of the high flag byte. The display checksum must pass. A key acknowledgement alone cannot prove the light came on. The operator’s confirmation covers the TUNE control. No SWR measurement or stored match was independently verified.

## TUNE interlocks and meter behaviour

A recorded 2K-FA standby reply was replayed through the Windows interface with a simulated port. Auto Tune was available and one TUNE key was sent after confirmation. A separate replay used a third-series 2K-FA standby LCD. No real serial commands were sent. The captures are excluded from the ZIPs.

Tests cover the LCD viewer open and closed, the normal display and SET pages, a delayed Standby response, a refused mode change, antenna and alarm changes, TX, cancellation and an invalid acknowledgement. On hardware, verify the correct display, TUNE indicator and eventual match yourself. The command acknowledgement alone cannot confirm a match.

The operator confirmed the LOW, MID and MAX full scales on the 2K-FA. Tests cover both layouts, all RF modes, scale changes, over-range readings, return timing, repeated RX samples, a new TX, alarms and disconnects. The tests also check that RF sample history clears immediately and other amplifier models retain their original scales.

## Command and meter tests

Synthetic tests exercise a 76-byte 2K-FA status stream, the direct TUNE request and acknowledgement, confirmation cancellation, a second click while busy, antenna changes and interlocks during transmit, bypass, warnings or alarms. A separate test checks the menu key on a synthetic ANTENNA page. These tests do not measure RF or confirm a stored match.

The 2K-FA high-power display test uses 0, 600, 1200, 1800, 2000, 2400 and 2401 W. The gauge reaches full scale at 2400 W. Both styles are checked at full and half scale and in AVG and sample peak modes. See the [2K-FA front panel illustration](https://www.spetlc.com/images/download/2K-FA/Depliant_2K-FA_EN.pdf) and sections 8, 10 and 11 of the manual below.

## Menu navigation, rendering and serial communication

This release builds on the public v4.8.1 source at `e7a9e50011d4a128abb50d92148890a6f5c2b917`. Tests used Windows x64 with Python 3.12, Tk 8.6, Pillow 13 and pySerial 3.5.

The synthetic 2K-FA test exercises the Tk buttons, command queue, worker, serial framing, reply validation and display. Tests check each menu key, command blocking during TX, cancellation, model mismatch, bad acknowledgements, LCD corruption, a physical-display fallback and the original 75/76-byte status variants. The LCD test splits a synthetic 371-byte screen at all 370 internal byte boundaries.

An independent offline check used a captured 1.3K-FA home frame and five published 2K-FA screen grids. The 2K-FA grids were put into synthetic frames for replay. The decoded cursor matched CONFIG, ANTENNA, CAT and MANUAL TUNE. The original captures are excluded from this distribution.

A four-second simulated serial run with all six meters moving showed approximately 42 distinct analogue needle positions per second and 37 segmented marker positions per second, compared with roughly 2 per second in v4.8.1. The measurement sampled Tk canvas coordinates at 1160 × 830 on this Windows PC. It does not measure monitor refresh or RF sampling. Actual performance varies. The target rate is a rendering preference.

These simulations do not verify RF output or saved CAT or antenna settings. The LCD format is based on observations and may vary across firmware or LAN bridges. Only checksum-valid full frames are displayed. Unknown symbols can appear blank. The setup keys use the regular SPE command path and check status before each press. An acknowledgement cannot establish that the amplifier saved a choice.

## References

- [SPE Application Programmer’s Guide, pp. 5–10](https://www.spetlc.com/images/download/SPE_Application_Programmers_Guide.pdf)
- [SPE Expert 2K-FA manual, chapter 10](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.3.0.pdf)
- [Expert Amp Server display format notes](https://github.com/FtlC-ian/expert-amp-server/blob/main/docs/PROTOCOL.md) and [third-series display grids](https://github.com/FtlC-ian/expert-amp-server/tree/main/internal/server/testdata/third_series)

## Earlier v4.8.1 verification

22 December 2026 · Windows x64 package

## 2K-FA status replies

Three captured 2K-FA standby replies were each 76 bytes long. The extra comma sits between the two-byte checksum and the final CR/LF. Version 4.8 only accepted this variant from a 1.3K-FA. Version 4.8.1 also accepts it from a 2K-FA. The 67-byte payload and both checksum bytes remain intact.

Offline replay through the polling loop decoded all three replies. The parser also decoded the complete frame and every possible two-part split. It rejected all 608 single-bit alterations of the captured frame. This replay does not verify live hardware, RF output or control commands.

The public regression test uses a synthetic 2K-FA reply whose checksum contains a carriage return. It checks all 75 split points, both checksum bytes, the separator and the terminator. The suite also checks the standard 75-byte response and the earlier 76-byte 1.3K-FA response.

## Earlier 1.3K-FA verification

A user confirmed the original 1.3K-FA V1 USB connection on 21 December 2026 using the 4.8 preview.

## Previous offline firmware compatibility results

All 41 extracted test files could be opened, rebuilt byte-for-byte without edits, edited with both presets, saved to a new name and reopened. They represent 38 distinct input byte streams and 32 extension/revision combinations. The collection includes duplicate and previously edited samples. There is one distinct real PK5 revision.

| File type | Files | Revisions | Distinct CAT offsets | Distinct operating offsets |
| --- | ---: | ---: | ---: | ---: |
| PK1 | 8 | 7 | 5 | 7 |
| PK2 | 16 | 13 | 8 | 12 |
| PK3 | 9 | 7 | 6 | 7 |
| PK4 | 7 | 4 | 3 | 4 |
| PK5 | 1 | 1 | 1 | 1 |

A detector based on one address per extension would miss supported revisions. The program reads the block order and the two data banks, locates the CAT identifier pattern and operating row headers, and checks the entire sequence of non-frequency fields and the end marker. It checks ranges, checksums and unchanged rebuilding. A known normalised fingerprint supplies a named profile. An unfamiliar matching layout gets an AUTO profile tied to the input’s remaining bytes. An AUTO result is structural evidence only. It cannot identify the device, authenticate the manufacturer or verify separate TX permissions.

**82 simulated variants passed.** For each of the 41 files, one copy had unrelated data changed with the tables in place. A second copy also moved both tables over packet boundaries and changed both bank lengths. The editor rediscovered each pair, reopened the edited copy, and preserved every payload byte outside the permitted fields. These tests model changing versions. They do not predict every future release or locate power, mode or fan code.

Tests also rejected duplicate tables, altered filter/slot/band metadata, invalid edges, altered block markers, truncation, bad checksums, damaged table endings and conflicting known extensions. Distinct rows with overlapping edges remain invalid except for the reviewed within-band sharing in the 2011 format and the original two-kHz PK5 overlap. Three separate early experimental copies require explicit repair. Each repair changed two payload bytes plus sums. The unmodified inputs stayed on disk.

The totals include modified and repeated copies. The source tests can check a local package collection without distributing the firmware.

## June 2026 package details

All offsets below are hexadecimal and relative to the start of their own unframed bank. They are observations for these files only.

| Package | CAT offset | Operating offset | Row bytes | Rows | First 10 m slot | Stored filter ID |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| PK1 | 0x5908 | 0x18764 | 18 | 154 | 98 | 1 |
| PK2 | 0x635C | 0x1E108 | 28 | 155 | 98 | 8 |
| PK3 | 0x635C | 0x1E108 | 28 | 155 | 98 | 8 |
| PK4 | 0x636C | 0x1E950 | 28 | 155 | 98 | 8 |
| PK5 | 0x636C | 0x1E7DC | 28 | 172 | 118 | 8 |

- PK1–PK4 previously began six bytes into each row. Moving the start back six bytes corrects the tuner and filter values while retaining the frequency field locations.
- The supplied PK2 and PK3 share a SHA-256 digest. AmpSuite retains the selected extension and warns about the shared payload.
- PK5 has 35 operating rows for 10 m, 18 for 6 m through 54.249 MHz and a final read-only additional row. The previous count of 155 omitted 17 rows. Slots 134 and 135 overlap at 27.998 and 27.999 MHz. The lookup shows both. Reversed hold pairs at slots 118–129 are preserved during unchanged rebuilding. Presets can change hold edges when they move an operating edge.
- The separate 17_05_11_A PK1 stores 134 compact 12-byte rows. The CAT routine reads ten six-byte records. Both lookups use inclusive comparisons. Adjacent tuner slots within one band can share an endpoint. No 60 m row is added.

## What the amplifier would display

For 22_10_24_A_V3 PK2, the split preset produced exactly the bytes used for the private Workbench 4.7.1 display test. The split package SHA-256 was `2703e8d0ae27ec5daa06f30e46cd4beea594a97a59592878fd9f717956c8c07e`. The release regression test compares the generated bytes to this digest. The test ran selected controller routines for both CAT inputs and a simulated frequency counter, comparing display writes with shadow display contents.

| Frequency | CAT ID | Simulated BAND field | ATU slot | Filter ID |
| --- | --- | --- | ---: | ---: |
| 26.000 MHz | 08 | 12 m | 97 | 7 |
| 26.001 MHz | 08 | 10 m | 98 | 8 |
| 27.555 MHz | 08 | 10 m | 98 | 8 |
| 27.899 MHz | 08 | 10 m | 98 | 8 |
| 27.900 MHz | 09 | 10 m | 98 | 8 |

The CAT change does not add an 11 m label. The 10 m operating row still controls the displayed band. When tuning upwards on the counter input, 28.100 MHz can retain slot 98 inside its hold range through 28.114 MHz. A fresh start at 28.100 MHz selects slot 99. The static table lookup reflects the fresh-start row. [AmpSuite-V3-LCD.csv](AmpSuite-V3-LCD.csv) records the 30 stepped samples and fresh-start comparisons.

These results are specific to the stated V3 package and state assumptions. They do not simulate the entire device, actual relay switching, tuning, permitted power, RF output, firmware transfer or the physical LCD. No amplifier was connected.

## Reproducibility

The offline checks used Python 3.12 on Linux with a virtual graphical display. The Windows release workflow runs tests with public fixtures, packages the app and launches its GUI smoke test before publication. The smoke test requires the front panel, settings and the first animation frame. The program runs independently of the manufacturer's updater.

For local regression tests, set M9XDT_COLLECTION to a flat directory of the owner’s raw PK files. M9XDT_FIRMWARE_TEST_DIR and M9XDT_LATEST_FIRMWARE_TEST_DIR can point to that directory. M9XDT_EARLY_EDITS points to the separate folder containing three previous experimental edits. Run `python -m unittest discover -v` with a graphical display. Without those files the corresponding tests skip. No PK contents are distributed.

The reported hardware checks cover the 1.3K-FA V1 connection, 2K-FA display and 2K-FA TUNE control. They do not establish RF performance or verify firmware transfer. The software is independent of SPE. Use at your own risk.
