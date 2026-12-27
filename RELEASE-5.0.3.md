# M9XDT AmpSuite v5.0.3 — direct TUNE and raw status test

Windows x64 test prerelease based on v5.0.2. Stable v5.0 and prior test builds remain available for rollback.

## TUNE
- In Standby/RX, clicking TUNE sends one documented front-panel TUNE key (0x09), with no confirmation pop-up, automatic Standby transition, PTT or repeated key while a request is pending.
- A warning without an alarm, including S / N (antenna SWR warning / no alarm), no longer blocks TUNE. AmpSuite continues to show both actual warning/alarm fields. Fresh status, a selected antenna, supported model/ATU context, a clear alarm field and known setup-page restrictions still apply. All amplifier protection remains intact.
- The TUNE indicator mirrors validated LCD responses, including physical key changes. Acknowledgement establishes receipt, not a successful tune. No software-generated warning if the indicator is absent or unlit.
- Dashboard layout, power meter and independent stacked antenna/ATU SWR meters are unchanged.

## Raw status diagnostics
- The complete v5.0.2 diagnostics are retained: timestamps, validated 75/76-byte frames, original warning/alarm byte offsets and values, checksums, HEX and ASCII, both independent SWR fields and up to 600 recent attempts.
- S / N is a warning only. Clearing the stored alarm history may not clear a warning in live status. Do not mask it or invent N / N. Original 1K-FA retains its separate binary diagnostics.

## Test procedure
1. Close other control clients. Connect with the amplifier in Standby/RX, on its normal display.
2. Open Status diagnostics and use Copy latest (or Export status report). Check the exact warning and alarm bytes. Compare the physical front panel with the captured status, including after clearing an existing alarm history.
3. With the correct antenna and internal tuner selected, click TUNE in AmpSuite. Compare it with the physical TUNE key. No modal warning should be produced merely because the status is S / N. Follow the manufacturer's normal tuning procedure. Do not create a fault or transmit merely to provoke a warning.
4. Export the status report and share only after reviewing it. The report remains local until shared.

Automated checks use simulated amplifier replies; physical amplifier testing is still required. No amplifier firmware is changed by this release.
