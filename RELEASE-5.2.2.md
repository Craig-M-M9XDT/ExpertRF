# ExpertRF v5.2.2

Maintenance release correcting the remote browser dashboard's vertical scroll jump after a command.

## Changes

- Keep the amplifier cards, LCD/menu controls and power-control panel in the page layout during command acknowledgement and status refresh.
- Remove the temporary dashboard collapse that caused Safari and other mobile browsers to lose their scroll position.
- Keep keys disabled until a fresh status response is received, including after a transient read failure. Suppress potentially stale telemetry while refreshing and retain the command acknowledgement.
- Preserve existing browser credentials, locally saved amplifier permissions, SmartSDR TCP, USB remote power and amplifier firmware. Version 5.2.1's dedicated mobile login form remains unchanged.

## Upgrading

Stop Remote, exit ExpertRF, keep the previous executable as a backup and run v5.2.2 under the same local user account. Start Remote and open the displayed HTTP address. Do not reset saved login or amplifier permissions merely to upgrade.

## Verification and limitations

The release workflow requires native Windows, Linux and macOS regression/package checks, a headless Raspberry Pi package, and mobile-sized Chromium/WebKit browser tests. The scroll regression uses a simulated amplifier and deliberately delays and fails an immediate status fetch; it checks that the cards remain visible, the scroll offset is maintained and duplicate commands are blocked. Physical iPhone/Safari and amplifier validation remain necessary.

Use an isolated trusted LAN or encrypted VPN. HTTP and raw SmartSDR TCP are unencrypted. Existing model limits and equipment safety checks are unchanged. No amplifier firmware update is needed. Windows packages have no publisher signature; macOS packages are ad hoc signed.
