# M9XDT AmpSuite v5.0.8 — SPE USB Power On (cross-model patch)

**Recommended updated download:** [M9XDT-AmpSuite-v5.0.8-USB-Power-On-Windows-x64.zip](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/download/v5.0.8/M9XDT-AmpSuite-v5.0.8-USB-Power-On-Windows-x64.zip) · [Patch SHA-256 checksum](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/download/v5.0.8/SHA256SUMS-USB-Power-On.txt).

Version remains **5.0.8**. This patch expands the original 2K-FA-only wake implementation; the existing release/tag and its original assets are preserved for rollback.

## USB remote power compatibility

| Model | Evidence and eligibility |
|---|---|
| Expert 1.3K-FA (13K) | Community-confirmed DTR/RTS pulse; enabled |
| Expert 1.5K-FA (15K) | Ronald Panetta's hardware-tested Python sequence; enabled |
| Expert 2K-FA (20K) | M9XDT physical standalone USB wake validated; enabled |
| Expert 1.5K-Taurus (15T) | SPE documents USB remote power; pulse experimental |
| Expert 1.0K-Taurus (confirmed 10T) | SPE documents USB remote power; pulse experimental |
| Original 1K-FA RS-232, ambiguous 10K, LAN | Not enabled; different/unverified transport or identity |

1. Connect once over direct USB and confirm the model. Switch the amplifier off using Power off if supported or the physical front panel. Wait for the connection to close.
2. Select **USB Power on** on the unchanged port. Confirm the rear mains switch is on, front panel off, and RF/PTT inhibited.
3. One DTR/RTS pulse, then a read-only status poll requiring the same identified model and valid checksum before normal monitoring reconnects. No retries of the wake pulse. No wake on ordinary Connect, startup or port discovery.

No firmware modification. The independent 2K-FA tester physically succeeded on 29 December 2026 (COM19, 115200 baud, 76-byte Standby/RX status). AmpSuite integration is tested offline; physical integrated testing still required for each hardware variant. Taurus USB ON is vendor-supported, but the exact pulse remains experimental and is identified as such in the confirmation dialog. Existing model-specific RF and OFF-key restrictions are unchanged.

Credit: Ronald Panetta (WB2WGH) originated the earlier Node-RED Python wake script; Adrian Fewster passed it on. Ian Ferrell's newer Expert Amp Server / Node-RED integration demonstrates direct DTR/RTS signalling without the Python script and mirrors the amplifier LCD.

References: [Ronald's cross-model report](https://speexpertamps.groups.io/g/main/topic/amp_turn_on_via_api_serial/118749833); [1.5K-Taurus manual](https://www.spetlc.com/images/download/1.5K-FA_Taurus/User.Manual.EXPERT.1.5K-TAURUS.EN-rev.1.1.pdf); [1.0K-Taurus FAQ](https://www.spetlc.com/en/faq-10taurus-uk.html).

For rollback, use the original 2K-FA-only v5.0.8 ZIP and original SHA256SUMS.txt in the same release. The Git tag stays at the original published build; the patch source commit is listed below by the publishing workflow.
