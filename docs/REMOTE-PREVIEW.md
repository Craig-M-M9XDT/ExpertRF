# AmpSuite Remote — Test 4 development preview

Based on AmpSuite v5.1.1 and the dual-amplifier development branch
`849ef99e8e07e545104e72a2ffad39df8f8da5e3`. No release or main changes.
The Remote… button is available directly on both **Live amplifier** and **Dual USB**.
Live amplifier uses its existing USB/LAN connection (one amplifier, TCP 4001);
Dual USB can expose one or two amplifiers. No second serial connection is opened.
The original 1K-FA legacy RS-232 protocol is not supported for remote operation.
The firmware editor remains unchanged.

## First test (no hardware)

1. Start AmpSuite, open **Dual USB**, choose the 1.3K or 2K-FA demo.
   For the 2K demo select the two simulated ports, then Connect both.
2. Find **Remote…** at the bottom of Dual USB. Leave the bind address
   at **127.0.0.1**, HTTP port **8787**, and SmartSDR client blank.
   Select Start remote server. The gateway starts read-only.
3. Open its displayed HTTP URL in a browser on this computer.
   Copy the temporary token from the Remote dialog and enter it.
   The responsive dashboard shows the two units, status, RF output,
   SWR, voltage, current, temperature, band, input, antenna and alarms.
   Simulation is labelled. The browser polls authenticated JSON about
   every 220 ms; no unprotected UDP broadcast is sent.
4. On the local AmpSuite desktop select **Independent**. Enable remote
   control in the Remote dialog, explicitly confirm, and try the
   simulated B level or display key. Verify A does not change.
5. Select Stop remote server. Exiting/changing the demo or closing the
   application also stops the server and invalidates its token.

## Single Live amplifier

Open the regular **Live amplifier** page, connect the amplifier normally and
select **Remote…** in its top toolbar next to Connect. Start the server and use
the temporary browser token, or set the permitted SmartSDR client address and
use TCP 4001. The remote browser displays only Amp A. Status and controls
use the existing connection/worker; there is no need to open Dual USB or
disconnect/reconnect. Only one of the Live amplifier and Dual USB servers
can be running in the application at a time. Stop the other server first.
Remote controls are blocked during local pending operations, menu use,
active tuning, TX, or stale status. Changing connection revokes authorization.

## Local LAN / remote VPN

For a physical test first verify each direct USB amplifier separately
on Live amplifier or Dual USB, in receive, with RF drive/PTT disabled. Use one or two USB
connections. Choose the computer's **specific private LAN or VPN IPv4
address** in Remote. Start the server manually; it does not autostart.
On another device open the displayed URL and enter its temporary token.
For off-site access connect the client and station PC to the same
trusted encrypted VPN (for example Tailscale). Bind to its private VPN
IPv4 address and permit only trusted clients in the VPN/firewall. Do not
port-forward this service or the raw TCP endpoints to the public internet.
In temporary-token mode HTTP tokens and raw SPE data are plaintext on
the underlying network. Use an isolated trusted LAN or encrypted VPN.
Optional browser password-proof mode requires HTTPS; raw SPE stays
separate and unencrypted. A changing station assignment/paired selection revokes
control permission, and the default is always monitoring only.
The token is random per server start, not saved or included in URLs.

### Persistent settings (Test 4)

Separate single and dual profiles retain the specific bind IPv4, browser
port, trusted SmartSDR peer IPv4 and SPE A/B TCP ports in local user
configuration. Use **Save connection settings**, or start successfully
to save. Default ports remain 8787, 4001 and 4002; custom SPE TCP ports
(including 7388) are supported. The dialog displays the active ports.
No automatic start, authorization, session token or control state is
restored. Temporary token text is masked; copy deliberately when needed.

### Optional browser password-proof login (development preview)

Stop the server and choose **Configure browser login**. Set a local
username and strong 12–128 printable ASCII character passphrase, and
select a trusted PEM certificate and matching unencrypted private key
(protect that key locally). Browser login requires HTTPS and the browser
must trust the certificate and use a matching hostname/IP. If you use
a certificate for your VPN DNS name, replace the displayed IP in the
HTTPS URL with that certificate's DNS name. Do not bypass certificate
validation. Never expose either endpoint to the public Internet.

The browser derives and sends a one-time SCRAM-SHA-256 proof, not the
password. The station persists only the username, salt, stored key,
server key and certificate/key paths locally. The username and proof
travel inside HTTPS; the session token is held only in the browser page
and expires after one hour. Each challenge expires after 30 seconds
and can be used only once. Account mode disables the old shared token
login. Logout revokes its session; stopping the server revokes all.
The account may be removed by a deliberate local action; this returns
to temporary-token mode on the next start. Existing sessions are not
changed by edits to stopped-server configuration until restart.

Marcus's raw SPE TCP driver has no password-proof mechanism. It remains
restricted to the selected client IPv4, and ordinary control still needs
separate local approval. Use a trusted encrypted VPN for remote SPE.
This password-proof feature is experimental, not an independently
audited general-purpose authentication service. Do not reuse a valuable
password. Physical browser/iOS and certificate setup still need testing.

## Marcus Roskosch SmartSDR for iOS / Mac

The official SmartSDR manual documents the SPE Expert type (1.3K-FA,
1.5K-FA and 2K-FA) via a raw TCP serial-to-LAN adapter:
https://documents.roskosch.de/smartsdr-ios/index.html#amplifier
https://documents.roskosch.de/smartsdr-mac/index.html#amplifier

Enter the SmartSDR device's specific LAN or VPN IPv4 address in the
optional SmartSDR client field in AmpSuite. This enables the two
source-IP-restricted raw TCP listeners: A = 4001 and B = 4002.
In SmartSDR choose Tools → Amplifier → SPE Expert → Network (TCP).
Enter the AmpSuite host IP and **4001** for A or **4002** for B.
Open the panel and connect. The Live amplifier screen exposes only port 4001. The official driver is single-amplifier,
so use one selected port in SmartSDR; the AmpSuite browser shows both.
The raw bridge accepts both the standard 6-byte SPE status poll and the
8-byte poll sent by Marcus's SmartSDR client (55 55 55 01 90 90 0D 0A).
One optional CR/LF terminator is consumed after each six-byte frame,
including when split across TCP reads. The original checksum-validated
75/76-byte status frame is returned unchanged. Test 3 fixes the disconnect
after the first status response seen in the physical SmartSDR log.
It does not forward arbitrary bytes, modem lines, LCD, tune, menu,
firmware or unknown commands. Read-only until the operator separately
enables SmartSDR control in the local Remote dialog. The raw protocol
has no password, so only permit a trusted fixed peer IP over an
isolated LAN or VPN. SmartSDR iPhone telemetry was physically confirmed on a 2K-FA with
Test 3. Other models, off-site VPN use and command acknowledgements
still need physical validation. Unsupported keys close the TCP connection;
SmartSDR may report no answer. Don't retry an uncertain command.

## Versioned browser API

GET /api/v1/status
Authorization: Bearer <temporary token>
Returns version, snapshot revision, simulation flag, paired mode,
A/B amplifier data or null, single/dual mode, permitted actions and pair status.
POST /api/v1/control
Authorization: Bearer <temporary token>
Content-Type: application/json
{"target":"A","action":"power","revision":42}

Use the current status response's revision; it is invalidated by a
relevant state/session/permission change and consumed by an accepted
operation. Success is reported after the serial command is acknowledged
and the requested result confirmed. On error/timeout inspect the equipment;
do not replay the request. Paired remote controls are intentionally
limited to authenticated Standby-both after local authorization;
combined readings are not measured CO1-2 output. Raw controls are disabled
in paired mode. Incoming requests expire, and existing local fresh-state,
warning/alarm and RX/TX checks remain authoritative. No remote PTT, tune,
USB wake, power-off, firmware editor or protection bypass. Disconnect
does not automatically switch amplifier mode or guarantee RF shutdown.

## Validation

Loopback HTTP and TCP integration checks exercise real in-memory SPE
workers, token gating, independent control, exact status reply frames,
raw peer filtering, cancellation, replay protection and stalled owner
fail-closed behavior. Native desktop/packaging tests are run via the
development-only GitHub workflow. No physical amp or actual SmartSDR
client was connected during these automated checks.
