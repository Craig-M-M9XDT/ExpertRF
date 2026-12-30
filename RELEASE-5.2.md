# ExpertRF v5.2.0

AmpSuite is now ExpertRF. The repository and application branding have changed. Existing local settings and browser sign-ins are retained.

## Updated v5.2.0 packages

This refresh replaces the first v5.2.0 downloads. Download again for Taurus remote support. The BUILD-INFO file identifies the source commit.

## Changes

- Rename the front-panel setting to **Standby / bypass RF scale**. Auto, 100 W and 200 W remain available.
- Model, band and power-level dependent meter scales apply to desktop and browser displays.
- Single-amplifier remote controls and browser sign-in retain separate permissions and local approval.

## Verification and limits

Automated tests use simulated amplifier traffic. Physical validation remains outstanding, especially 1K Taurus Half/Full mapping and remote controls on actual amplifiers. Keep an operator at the equipment during checks. Use a trusted LAN or encrypted VPN. HTTP and SmartSDR TCP are not encrypted by ExpertRF. Independent remote control covers the 1.3K-FA, 1.5K-FA, 2K-FA and both confirmed Taurus models. The 1.5K Taurus uses the normal model and state checks. On the 1.0K Taurus (`10T`), use Display and separately authorised Live browser LCD navigation in Standby/RX only. RF switching and remote power are disabled on that model. The ambiguous `10K` identity stays monitor-only. The original 1K-FA is excluded. Taurus USB wake remains local and experimental. Paired actions remain limited to the three FA models. Hardware confirmation is pending.

No amplifier firmware update is required. macOS packages are ad hoc signed and Windows packages have no publisher signature.
