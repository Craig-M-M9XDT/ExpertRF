# ExpertRF v5.2.0

AmpSuite is now ExpertRF. The repository and application branding have changed. Existing local settings and browser sign-ins are retained.

## Changes

- Rename the front-panel setting to **Standby / bypass RF scale**. Auto, 100 W and 200 W remain available.
- Model, band and power-level dependent meter scales apply to desktop and browser displays.
- Single-amplifier remote controls and browser sign-in retain separate permissions and local approval.

## Verification and limits

Automated tests use simulated amplifier traffic. Physical validation remains outstanding, especially 1K Taurus Half/Full mapping and remote controls on actual amplifiers. Keep an operator at the equipment during checks. Use a trusted LAN or encrypted VPN. HTTP and SmartSDR TCP are not encrypted by ExpertRF. Original 1K-FA and Taurus remote control remain outside the supported scope.

No amplifier firmware update is required. macOS packages are ad hoc signed and Windows packages have no publisher signature.
