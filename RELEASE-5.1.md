# M9XDT AmpSuite v5.1 — Native cross-platform release

The next AmpSuite release brings the tested performance development work to the main branch, with separate portable native packages for **Windows x64, macOS Apple Silicon, macOS Intel and Linux x64**.

## What's new
- Improved status scheduler: repeated menu LCD reads no longer starve normal telemetry.
- Adaptive direct-USB TX status polling, targeting up to 8 Hz on responsive, validated modern protocol replies from supported 1.3K-FA, 1.5K-FA and 2K-FA. RX, LAN, slower connections, warnings/alarms and legacy devices retain the established cadence (about 5 Hz). Actual timing depends on the amplifier and transport.
- Reduced redundant display updates and meter calculations; coalesced expensive analogue meter redraws during resizing. Existing meter samples, alarm handling and command interlocks are retained.
- Read-only status diagnostics include host-side exchange time in milliseconds.
- Native platform font, serial-device descriptions and appearance preferences. USB Power on from v5.0.8 is retained, with the same model and safety restrictions.

## Download
Choose the asset for your operating system and processor. Extract before launching. No Python installation or amplifier firmware update is needed.

- Windows x64: portable executable (ZIP).
- macOS Apple Silicon (arm64): native .app (ZIP).
- macOS Intel (x64): native .app (ZIP).
- Linux x64: portable executable (tar.gz; built against Ubuntu 22.04 for compatibility).

See START-HERE-5.1.md inside the download and SHA256SUMS.txt on the release. The Windows and Linux builds are unsigned; macOS builds use local/ad-hoc signing and are **not Apple Developer ID signed or notarised**. Do not disable system-wide security protections. A supported graphical desktop and working USB serial driver/device permission are required.

## Verification and limitations
- The physical 2K-FA Windows development test returned an accepted 76-byte Operate/RX frame, matching 0x0D7B checksum, N/N warnings and alarms and a 21.9 ms host exchange. A single sample does not prove sustained TX sampling rate.
- CI exercises the public source and GUI regression suite and launches each extracted native executable/application in a smoke test. Private owner-supplied firmware fixtures are not redistributed.
- No physical amplifier connections were tested by the macOS/Linux runners. First verify serial access, live readings and controls in RX with RF/PTT inhibited. USB wake, legacy/other-model compatibility and TX cadence remain hardware-dependent.
- The firmware editor, model safeguards and explicit USB wake confirmation are unchanged. Taurus wake remains experimental. No amplifier firmware is supplied.
- v5.0.8 remains available for rollback. Close other serial clients before connecting.

USB remote wake research credit: Ronald Panetta’s earlier Node-RED implementation, shared by Adrian Fewster; Ian Ferrell’s independent Expert amplifier work also provided context on DTR/RTS and display behaviour. See the v5.0.8 release for original credits and limitations.

Craig Magee — M9XDT
