# M9XDT AmpSuite v5.0.1 — front-panel control and TUNE indicator test

Control-access correction based on v5.0. This is a Windows x64 test prerelease; the stable v5.0 release remains available for fallback.

## Changes

- Ordinary modern-protocol front-panel keys (SET, Prev, Next, CAT, Display, Input, Antenna, band and power level) are available in RX even when the amplifier indicates a warning or alarm. This allows you to inspect alarms rather than being locked out of the menu. Confirmed power-off remains available in RX.
- Unavailable or stale LCD mirror data no longer disables ordinary navigation. The mirror retries automatically with a bounded delay; use the physical display to confirm selections if the mirror is unavailable. The amplifier decides which documented keys it accepts.
- TUNE indicator monitoring now runs throughout the connection using checksum-valid LCD replies, including when TUNE is pressed on the physical amplifier. The TUNE button indicates confirmed lamp illumination. A failed read is not treated as a confirmed lamp-off state.
- RF-enable, automatic TUNE and manual ATU edits retain their separate context checks; commands still require fresh RX status and one acknowledgement. The original 1K-FA and candidate 1.0K-Taurus model-specific limitations remain.
- No firmware changes or new amplifier protection bypasses. No automatic PTT, repeated key or remote power-on.

## Testing

1. Close SPE Term and earlier AmpSuite instances. Connect to the normal USB/RS-232 or supported LAN port with RF drive disabled and the transceiver in RX.
2. Open Amp menu. Verify SET, Prev and Next on the physical display. If an alarm is already present, confirm these keys remain available for inspection. Do not deliberately generate an alarm.
3. Confirm dashboard controls reflect the amplifier; verify a physical TUNE indicator change in normal approved operating conditions.
4. Report exact amplifier model, firmware, connection type and any unexpected behaviour.

Automated tests use simulated devices and do not prove real-hardware behaviour. The TUNE LCD flag was previously identified on the 2K-FA; the 1.3K/1.5K/Taurus interpretation needs physical validation. Original 1K-FA support remains experimental.
