# AmpSuite Remote — development preview 1

Based on AmpSuite v5.1.1 and the dual-amplifier development branch
`849ef99e8e07e545104e72a2ffad39df8f8da5e3`. No release or main changes.
The preview uses the Dual USB page for either one amplifier (A or B) or two.
Existing Live amplifier and firmware editor behavior are unchanged.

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

## Local LAN / remote VPN

For a physical test first verify each direct USB amplifier separately
on Dual USB, in receive, with RF drive/PTT disabled. Use one or two USB
connections. Choose the computer's **specific private LAN or VPN IPv4
address** in Remote. Start the server manually; it does not autostart.
On another device open the displayed URL and enter its temporary token.
For off-site access connect the client and station PC to the same
trusted encrypted VPN (for example Tailscale). Bind to its private VPN
IPv4 address and permit only trusted clients in the VPN/firewall. Do not
port-forward this service or the raw TCP endpoints to the public internet.
The built-in HTTP service has no TLS; HTTP token and raw SPE data are
plaintext on the underlying network. Use an isolated trusted LAN or
encrypted VPN. A changing station assignment/paired selection revokes
control permission, and the default is always monitoring only.
The token is random per server start, not saved or included in URLs.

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
Open the panel and connect. The official driver is single-amplifier,
so use one selected port in SmartSDR; the AmpSuite browser shows both.
The raw bridge replies to the standard 6-byte status poll using the
original checksum-validated 75/76-byte frame from that amplifier.
It does not forward arbitrary bytes, modem lines, LCD, tune, menu,
firmware or unknown commands. Read-only until the operator separately
enables SmartSDR control in the local Remote dialog. The raw protocol
has no password, so only permit a trusted fixed peer IP over an
isolated LAN or VPN. SmartSDR physical-client compatibility still
requires an actual iPhone/iPad/Mac test, particularly the 76-byte
format and command timing. Unsupported keys close the TCP connection;
SmartSDR may report no answer. Don't retry an uncertain command.

## Versioned browser API

GET /api/v1/status
Authorization: Bearer <temporary token>
Returns version, snapshot revision, simulation flag, paired mode,
A/B amplifier data or null, permitted actions and pair status.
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
