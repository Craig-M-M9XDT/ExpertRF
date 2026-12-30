# M9XDT AmpSuite v5.1.1 — Taurus connection fix

AmpSuite now accepts both 75-byte and 76-byte status replies from the **1.5K Taurus** (`15T`) and **1.0K Taurus** (`10T`). The previous version could show “Invalid legacy status frame” when a Taurus sent a comma after the checksum. The fix applies to USB / serial and compatible LAN connections. No firmware update is required.

The checksum, field validation and control restrictions still apply. The original 1K-FA retains its separate RS-232 protocol. The ambiguous `10K` identity remains monitor-only with 75-byte replies.

## Download

| Platform | File |
| --- | --- |
| Mac with Apple Silicon, including M1 | M9XDT-AmpSuite-v5.1.1-macOS-arm64.zip |
| Mac with Intel processor | M9XDT-AmpSuite-v5.1.1-macOS-x64.zip |
| Windows x64 | M9XDT-AmpSuite-v5.1.1-Windows-x64.zip |
| Linux x64 | M9XDT-AmpSuite-v5.1.1-Linux-x64.tar.gz |

Check the archive against **SHA256SUMS.txt**, extract it and read **START-HERE-5.1.1.md**. The macOS apps are ad-hoc signed and have no Apple notarisation. Windows and Linux packages are unsigned.

## Checking a Taurus connection

1. Close SPE Term and other serial clients. Power the amplifier on manually and keep it in Standby/RX.
2. For direct USB, select **Settings → Connection → USB / serial** and the amplifier’s port. On macOS this is usually a `/dev/cu.*` device. Choose **Done → Connect**.
3. Check the displayed model, mode and warning fields against the amplifier. **Settings → Status diagnostics** should show an accepted frame with a matching checksum.
4. If it fails, use **Export status report** and review it before sharing. Include the model, firmware version, operating system and exact error.

## Test coverage

Offline tests covered both Taurus models, all three modern FA models and three original 1K-FA revision IDs. FA verification included recorded status data. Taurus and original 1K-FA tests used simulation. The fix still needs confirmation on physical Taurus hardware.

[Previous v5.1 packages](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/tag/v5.1) remain available.
