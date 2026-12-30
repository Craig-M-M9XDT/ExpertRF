# AmpSuite v5.1.1 — Start here

Download and extract the package for your OS and processor into a new folder. Use one amplifier client at a time and close older copies first. This is not a firmware update; no Python installation is required.

| Platform | Download | Launch |
|---|---|---|
| Windows 10/11 x64 | M9XDT-AmpSuite-v5.1.1-Windows-x64.zip | Open M9XDT-AmpSuite-v5.1.1.exe |
| macOS Apple Silicon | M9XDT-AmpSuite-v5.1.1-macOS-arm64.zip | Open M9XDT-AmpSuite-v5.1.1.app in Finder |
| macOS Intel | M9XDT-AmpSuite-v5.1.1-macOS-x64.zip | Open M9XDT-AmpSuite-v5.1.1.app in Finder |
| Linux x64 | M9XDT-AmpSuite-v5.1.1-Linux-x64.tar.gz | Extract using the desktop archive manager or tar -xzf; run ./M9XDT-AmpSuite-v5.1.1 |

Windows executables are unsigned. Native macOS bundles are ad-hoc signed, not Apple Developer ID-notarised. Gatekeeper may prevent launch; check the official source and checksum before considering the normal per-app approval option in System Settings > Privacy & Security if offered. Do not disable Gatekeeper globally. The Linux binary is built on Ubuntu 22.04; newer compatible glibc/X11 or XWayland desktops may work, but not every distribution has been tested. Linux needs the appropriate serial driver and desktop user permissions (often dialout on Debian/Ubuntu); use your distribution's documented method and do not run AmpSuite as root. No ARM Linux binary is included in v5.1.1.

The release SHA256SUMS.txt lists the archive hashes. Appearance settings may be shared with the older version; older binaries remain available for rollback.

## Connect

For a 1.5K or 1.0K Taurus, switch the amplifier on manually and leave it in Standby/RX. Choose **USB / serial** for a direct connection. **Original 1K-FA RS-232** is a separate protocol for the original amplifier. On Apple Silicon, use the macOS arm64 app and the amplifier’s `/dev/cu.*` device.

1. Close other clients (SPE Term, Node-RED, earlier AmpSuite versions).
2. In Settings > Connection, choose USB / serial and select the amplifier port. On Windows this is a COM port, macOS typically /dev/cu.*, Linux typically /dev/ttyUSB* or /dev/ttyACM*. Use supported SPE LAN-UNIT configuration if applicable.
3. With RF drive and PTT inhibited, verify the physical amp and reported model, mode, warning/alarm state and live readings.
4. Settings > Status diagnostics > Export status report saves a bounded local capture including host exchange duration. Review before sharing.

Remote USB wake requires a previously identified supported direct-USB model, explicit confirmation, rear mains on and front panel off. Check the physical transition; Taurus support is experimental. See README.md and RELEASE-5.1.1.md for scope and limitations.

If you need to roll back, close v5.1.1 and launch v5.1 for your platform in its own folder. Do not run multiple clients against the same port.
