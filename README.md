# M9XDT ExpertRF v5.2.2

![M9XDT ExpertRF](assets/ExpertRF-banner.png)

Independent SPE Expert amplifier monitoring, control and firmware tools for Windows, macOS and Linux. A headless station package is also available for Raspberry Pi.

## Getting started

Download the appropriate package from [Releases](https://github.com/Craig-M-M9XDT/ExpertRF/releases). Extract it and run ExpertRF. See [the v5.2 guide](START-HERE-5.2.md) and [remote settings](docs/REMOTE-PREVIEW.md).

Under **Settings → Front panel**, use **Standby / bypass RF scale** to select Auto, 100 W or 200 W. Operate follows the reported amplifier model and power level.

Remote access is opt-in. Use a trusted LAN or encrypted VPN, and keep amplifier ports off the public Internet. Browser sign-in does not encrypt HTTP. Existing settings and browser login verifiers remain compatible. Version 5.2.1 introduced an in-page username/password form for mobile browsers without a native Digest pop-up or PEM files. Version 5.2.2 keeps the dashboard in place during remote commands.

Independent remote control covers the 1.3K-FA, 1.5K-FA, 2K-FA and both confirmed Taurus models. The 1.5K Taurus uses the normal model and state checks. On the 1.0K Taurus (`10T`), use Display and separately authorised Live browser LCD navigation in Standby/RX only. RF switching and remote power are disabled on that model. The ambiguous `10K` identity stays monitor-only. The original 1K-FA is excluded. Taurus USB wake remains local and experimental. Paired actions remain limited to the three FA models. Hardware confirmation is pending.

## Verification

See [verification notes](docs/VERIFICATION.md) and [v5.2.2 release notes](RELEASE-5.2.2.md). Physical amplifier validation remains necessary, including Taurus power-level mapping. No amplifier firmware update is required.

## Source and history

Run `python spe_firmware_editor.py` with Python, Tk, Pillow and pySerial installed. Run `python ci_remote.py` in a graphical session for regression checks. Historical documentation is in [README-legacy.md](README-legacy.md). Earlier releases remain available in GitHub Releases.
