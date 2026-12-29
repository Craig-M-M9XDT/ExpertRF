# M9XDT AmpSuite v5.0.8 — USB power-on

## New
- Dedicated **Power on** button for a previously connected and identified 2K-FA on its direct USB port in the current app session.
- After **Power off** releases the connection, select **Power on** and confirm the unchanged USB connection, rear mains ON, front panel OFF and RF/PTT inhibited.
- One explicit DTR/RTS modem-control wake pulse; no UART ON command, no automatic retry.
- Automatic reconnect and checksum-valid, matching 2K-FA status required before normal controls resume.

## Validation and scope
Craig Magee (M9XDT) physically verified OFF-to-ON on his 2K-FA over COM19, 115200 baud, on 29 December 2026 with the independent tester; its read-only status replied 2K-FA / Standby / RX with valid checksum (76 bytes). Integrated AmpSuite behavior is verified through offline transport and UI tests; physical integrated-app testing is still required. The button is intentionally disabled for other amplifier models, original 1K-FA RS-232, LAN and unverified ports. The app does not remember wake eligibility across restarts; manually power on and connect once to establish a fresh session.

Credit: Ronald Panetta (WB2WGH) originated the earlier Node-RED Python wake script; Adrian Fewster passed it on. Ian Ferrell's newer Expert Amp Server / Node-RED integration demonstrates the DTR/RTS signalling directly without that Python script and mirrors the amplifier LCD. AmpSuite uses the hardware-verified pulse, not Ian's UI.

## Download
Extract the Windows x64 ZIP to a fresh folder and run M9XDT-AmpSuite-v5.0.8.exe. No amplifier firmware change is needed. The existing previous release remains available at https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/tag/v5.0.7.
