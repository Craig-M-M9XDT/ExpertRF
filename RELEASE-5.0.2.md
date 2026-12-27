# M9XDT AmpSuite v5.0.2 — raw status and SWR diagnostic test

Windows x64 test prerelease based on v5.0.1. The v5.0 stable release and v5.0.1 test build remain available.

## Changes

- Dashboard shows the original warning/alarm codes and their separate SPE protocol descriptions. S / N is an antenna SWR warning / no alarm. Unknown codes remain visible instead of being treated as clear.
- New **Status diagnostics…** window shows the latest actually received status frame, timestamp, parser acceptance, received/calculated checksum, original warning/alarm bytes and raw HEX/ASCII. It retains the last sample after disconnect and explicitly marks it disconnected.
- Shows the two separate SWR fields: ATU SWR (usually zero-based offsets 33–37, before the tuner) and antenna SWR (39–43, antenna side), including the original padded ASCII bytes. RX values are not live RF measurements. The upper-right dashboard meter area is split horizontally: antenna SWR on top and ATU SWR below, using compact independent bar/numeric gauges. Both show a dash in RX or for invalid readings; original 1K-FA does not provide antenna SWR.
- Copy latest or export a local text report containing up to 600 recent status attempts, including rejected messages. No new status requests or control commands are sent by the diagnostics. No firmware changes or warning suppression.
- Original 1K-FA retains its separate legacy RS-232 report. Its binary flags are not interpreted using the modern ASCII offsets.

## Suggested test

Close other control clients; connect normally in RX. With Status diagnostics open, inspect the raw warning/alarm codes and checksum. If an existing warning is cleared using the physical amplifier, check whether the next received status changes to N / N, then export the report. Do not create a fault or transmit just to provoke a warning. Compare SWR fields with the physical display only during normal, approved operation.

Automated tests use simulated devices. A physical test is required to establish model-specific warning persistence and antenna-side SWR behavior. Diagnostic reports are saved locally and only shared deliberately.
