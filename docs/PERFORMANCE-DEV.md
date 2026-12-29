# AmpSuite performance development

Based on the published v5.0.8 USB wake patch. This branch is for development
and CI only; it does not change the application version, main, the release
tag or any release assets.

## Changes

- Prevent repeated menu LCD reads from indefinitely postponing status polling.
  Keep the existing serial worker, command acknowledgement and safety gates.
- Responsive, supported modern amplifiers on direct USB can target an 8 Hz TX
  status cadence (125 ms vs 200 ms). RX, LAN, legacy/unknown models, alarms and
  slow links retain the normal cadence; long exchanges do not cause bursts.
- Diff display text/style and enabled states before updating Tk widgets.
  Preserve every received meter sample; calculate meter readings once per
  frame. Coalesce expensive canvas-face rebuilds during window resize.
- Capture host-side status round-trip elapsed milliseconds in existing
  diagnostics. This is not a measurement of internal amplifier processing time.
- Test the native Tk UI under Windows, macOS and Linux CI (Xvfb on Linux);
  unexpected GUI skips fail CI. Windows CI also produces a portable test
  executable as an expiring Actions artifact, after a packaged startup check.
  No releases, installers or tags are published.

## Validation

The scheduler and simulated serial replies are covered by deterministic tests.
The nominal 5 to 8 Hz change is a target cadence, not a measured improvement
on an amplifier. Actual physical USB/RS-232/LAN performance remains unverified.
Use the existing status diagnostics and physical amplifier display to compare
RX and TX telemetry, alarm and stale-frame handling, menu navigation, power
on/off and reconnect against v5.0.8. Test different models and firmware revisions
before changing the default cadence in a public release. Test without RF drive
first; normal monitored station testing remains the operator's responsibility.

## Next stage

After native CI and hardware regression pass, measure UI CPU usage, latency,
frame rate, and serial failures with representative models and transports.
Then prepare native Windows, macOS (Apple Silicon and Intel as supported) and
Linux packages; check serial discovery, OS/device permissions, font/layout,
USB wake line behaviour, clean startup, packaging, signing and distribution.
CI source tests alone do not establish native package or hardware support.
