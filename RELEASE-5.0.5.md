# M9XDT AmpSuite v5.0.5 — 2K-FA alarm log and raw status test

Windows x64 test prerelease based on v5.0.4. The stable release and all prior test builds remain available. No amplifier firmware update is needed.

## What's changed

- **Clear alarm log** in Amp menu provides an experimental equivalent to the 2K-FA's simultaneous TUNE + OPERATE history-clear action. The single internal key was traced in stock 2K-FA application firmware; it has not yet been verified on physical hardware.
- Requires a connected 2K-FA in Standby/RX, no active alarm, a fresh checksum-validated LCD on the actual ALARMS LOG history page, and operator confirmation. No blind navigation, sequential TUNE/OPERATE, retransmission after an uncertain acknowledgement, RF keying, or protection override.
- Clearing stored history is irreversible; it does not reset a live warning/alarm or remove the underlying fault. AmpSuite reports BUFFER EMPTY only when confirmed by the LCD and preserves the actual warning and alarm codes. A retained S / N may persist until restart.
- TUNE, OPERATE, dashboard (including separate antenna/ATU SWR), and raw status diagnostics are unchanged. The export retains up to 600 status attempts with exact raw bytes, checksum results, UTC timestamps and independent SWR fields.

## Suggested test

1. Close other amplifier control applications. Connect with the radio on receive and the amplifier in Standby. Export a baseline status report; keep it locally unless deliberately shared.
2. In Amp menu navigate SET → ALARMS LOG. Check that the mirrored LCD shows the real history and the CLEAR HISTORY / [TUNE] & [OP] instruction. The button remains disabled outside the validated page or with an active alarm.
3. Record any history that you want to retain before confirming **Clear alarm log**. Watch the physical LCD and the result message. If the button stays unavailable or the command is unconfirmed, do not repeatedly send keys; report the displayed page and raw status diagnostics.
4. Export a new status report. Compare the actual warning/alarm codes before and after. Do not provoke a fault or transmit solely to generate a diagnostic. A persistent warning is not suppressed by the app.

This is a test prerelease, not a new stable release. Simulated protocol tests and the Windows startup check do not establish physical amplifier compatibility. Prior v5.0.4 remains available for rollback.
