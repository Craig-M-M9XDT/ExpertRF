# M9XDT AmpSuite v5.0.7

## 1.5K-FA connection fix

Some 1.5K-FA amplifiers return 76 bytes with an extra comma after the checksum. AmpSuite now accepts that reply, including the captured `15K` frame with a checksum of `0x0D3C`. Existing length, model, checksum and end-of-frame checks still apply. A rejected packet cannot supply trusted warning or alarm data.

Close SPE Term and other serial clients. In **Settings → Connection**, select **USB / serial** and the amplifier’s COM port. Choose **Done → Connect**. You can select the port without configuring a USB ID. Check the model, mode and RX indication against the front panel. **Settings → Status diagnostics** shows the byte count, checksum and parser result.

## Interface

- Removed the Releases page. The firmware editor still recognises local files using an internal index. No amplifier firmware is bundled.
- Included the RF meter icon for the executable, application windows and shortcuts.
- The startup screen, footer and exported diagnostics now use the same version number.

## Compatibility and testing

Recorded replies from 1.3K-FA, 1.5K-FA and 2K-FA units were replayed offline. Standard 75-byte replies remain supported. Only those three FA identities accept the extra comma. Taurus testing used simulated 75-byte replies. The ambiguous `10K` identity remains monitor-only. The original 1K-FA retains its separate 35-byte RS-232 protocol. Its three revision identifiers were tested in simulation.

No live amplifier, RF transmission or firmware update was involved in this test run. A live retest on the affected 1.5K-FA is still needed. This is an application update only.

## Windows x64

Extract **M9XDT-AmpSuite-v5.0.7-Windows-x64.zip** into a new folder and run **M9XDT-AmpSuite-v5.0.7.exe**. The separate **SHA256SUMS.txt** covers the ZIP. The copy inside the ZIP covers the executable. To roll back, close the app and run [v5.0.6](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/tag/v5.0.6) from its own folder.
