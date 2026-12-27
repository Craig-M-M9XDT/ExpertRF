# M9XDT AmpSuite v5.0.6 — Modern alarm log and Settings cleanup

Windows x64 test prerelease based on v5.0.5. Stable and earlier test releases remain available. No amplifier firmware update is needed.

## What's changed

- **Clear alarm log** supports the firmware-traced modern PK1–PK5 families: 2K-FA, 1.3K-FA, 1.5K-FA, 1.5K-Taurus and 1.0K-Taurus (confirmed 10T protocol identity). The v5.0.5 2K-FA button was physically confirmed to erase history by a tester. The additional models still require hardware verification.
- The action requires Standby/RX, no active alarm, a fresh validated ALARMS LOG page showing the history-clear chord, and explicit confirmation. The key is sent once and is never repeated after an uncertain reply. No RF keying or protection override. Original 1K-FA uses a distinct protocol and remains excluded; ambiguous 10K identity stays monitor-only. The 10T model has history-menu navigation enabled, not RF-related controls.
- **App settings → Status diagnostics** replaces the old monitor ATU / filter segments tab and its local rigctld follow/CSV functions. The separate dashboard diagnostics button is removed. The firmware editor still has its own table lookup and JSON diagnostics.
- Raw status diagnostics retain the latest 600 responses/attempts, checksum/parser results, UTC timestamp, exact warning/alarm bytes, HEX/ASCII, two separate SWR fields, copy, and report export. The export header reflects v5.0.6. No additional queries or control keys are sent by diagnostic viewing. Legacy RS-232 export remains under Settings → Connection.
- Antenna SWR/ATU SWR meters, warning descriptions and ordinary TUNE/OPERATE behavior are retained. The stored-history action does not clear live warnings. The 2K-FA firmware trace identifies a retained S flag; no normal operational warning-reset command has been verified. AmpSuite does not suppress the flag, trigger a firmware-update reset, or automate amplifier power cycling.

## Suggested hardware test

Close SPE Term and earlier AmpSuite instances. Extract the ZIP and launch the new executable. Leave the radio on receive and the amplifier in Standby. Open Settings → Status diagnostics and export a baseline. In Amp menu select SET → ALARMS LOG. Verify the mirrored display and preserve any history needed before confirming Clear alarm log. Confirm the actual display shows BUFFER EMPTY, then export another status report for comparison. If a button is unavailable or acknowledgement uncertain, stop and report the displayed page and diagnostic; do not repeatedly send keys or provoke a fault to test. A retained warning is separate from history, and the cause of any warning must be addressed before operation.

Automated source/protocol tests and Windows startup smoke testing do not establish physical compatibility with every amplifier. Use v5.0.5 or the previous stable release as a rollback if needed.
