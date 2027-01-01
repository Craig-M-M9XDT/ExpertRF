# ExpertRF v5.2.1

A maintenance release addressing a mobile browser login failure reported on iPhone Safari: the remote server was reachable but served a plain-text sign-in message instead of a usable username/password dialog.

## Changes

- ExpertRF serves its own responsive username/password form over the existing private-LAN HTTP address. No native HTTP authentication pop-up or PEM certificate is required for existing Digest accounts.
- Existing saved username/password verifiers and amplifier permissions remain compatible. Do not remove or recreate your account merely to upgrade.
- One-use SHA-256 proofs, peer-bound bearer sessions, sign-out, replay rejection, request limits and separately authorised amplifier controls are retained. The browser does not send the password or stored verifier in requests.
- Existing HTTPS account mode, temporary-token access, SmartSDR TCP, amplifier telemetry, USB recovery/power logic and amplifier firmware are unchanged.

## Upgrading

1. Stop the remote server and close ExpertRF.
2. Keep the previous executable as a backup, then extract and run v5.2.1 using the same local user account.
3. Start Remote and open the displayed HTTP URL from a device on the trusted LAN or encrypted VPN.
4. Enter the existing username/password in the new form. Do not delete AppData or re-enrol the amplifier unless required for unrelated reasons.

## Verification and limitations

The v5.2.1 test branch passed the Windows regression suite (342 tests run, 12 permitted skips), package extraction/startup, mobile-sized Chromium and WebKit browser tests and real HTTP/HTTPS proof checks using simulated station traffic. The main release workflow gates publication on native Windows, Linux and macOS checks, the Raspberry Pi headless package and both browser engines. Physical iPhone/Safari and amplifier operation have not yet been confirmed.

HTTP and raw SmartSDR TCP do not encrypt traffic. Use an isolated trusted LAN or encrypted VPN only, a unique long passphrase, and never forward amplifier ports to the public Internet. All existing model limitations and operator safety checks remain in effect. No amplifier firmware update is required. Windows packages are not publisher-signed; macOS packages are ad hoc signed.
