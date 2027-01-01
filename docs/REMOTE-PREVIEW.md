# ExpertRF Remote 5.2.2 test

Start in **Live amplifier → Remote…** for one amplifier. Check the model limits below before enabling control.
The single view uses its existing USB or LAN connection and one optional
SmartSDR listener. Test 7 settings and browser logins remain compatible.
Changing or removing the local account clears the remembered single-amp
control, LCD, SmartSDR control and power permissions. Approve these again
at the station only when ready. The original 1K-FA is outside remote support.
Independent remote control covers the 1.3K-FA, 1.5K-FA, 2K-FA and both confirmed Taurus models. The 1.5K Taurus uses the normal model and state checks. On the 1.0K Taurus (`10T`), use Display and separately authorised Live browser LCD navigation in Standby/RX only. RF switching and remote power are disabled on that model. The ambiguous `10K` identity stays monitor-only. The original 1K-FA is excluded. Taurus USB wake remains local and experimental. Paired actions remain limited to the three FA models. Hardware confirmation is pending.

## Optional simulator check using the existing Dual USB demo

1. Start ExpertRF, open **Dual USB**, choose the 1.3K or 2K-FA demo.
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
4. On the local ExpertRF desktop select **Independent**. Enable remote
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
address** in Remote. Start the server manually, or opt in to single-amplifier auto serve.
On another device open the displayed URL and enter its temporary token.
For off-site access connect the client and station PC to the same
trusted encrypted VPN (for example Tailscale). Bind to its private VPN
IPv4 address and permit only trusted clients in the VPN/firewall. Do not
port-forward this service or the raw TCP endpoints to the public internet.
In temporary-token mode HTTP tokens and raw SPE data are plaintext on
the underlying network. Use an isolated trusted LAN or encrypted VPN.
Username/password login uses SHA-256 Digest without PEM files; HTTP and raw SPE are unencrypted. A changing station assignment/paired selection revokes
control permission, and a new installation starts in monitoring mode.
The token is random per server start, not saved or included in URLs.

### Persistent settings (Test 5)

Separate single and dual profiles retain the specific bind IPv4, browser
port, trusted SmartSDR peer IPv4 and SPE A/B TCP ports in local user
configuration. Use **Save connection settings**, or start successfully
to save. Default ports remain 8787, 4001 and 4002; custom SPE TCP ports
(including 7388) are supported. The dialog displays the active ports.
Single-amplifier auto start and auto reconnect are optional persisted settings. Only explicitly remembered permissions can return after USB verification. Session tokens expire or end when the server stops. Temporary token text is masked; copy deliberately when needed.

### Username/password login (no PEM files)

Stop the remote server, choose **Configure browser login**, and set a
local username and a unique passphrase, preferably 15 or more characters.
The supported range is 4–128 printable ASCII characters.
Short passwords are easy to guess (including from a captured digest);
use a trusted LAN or encrypted VPN only, not an internet-facing listener.
Existing saved verifiers continue to work.
There are no certificate/key prompts. If you previously set up Test 4's
HTTPS login, replace the account with your chosen password. The old
HTTPS account still works as configured until you replace it.
Open the displayed HTTP URL. ExpertRF's own sign-in form asks for
username/password; it no longer relies on a native browser pop-up. The browser sends a one-use proof,
not the password; the stored verifier is password-equivalent for this
realm and must be kept private. The API session token is short-lived,
peer-bound, in page memory, and revoked on Disconnect or server stop.
The browser may offer to remember your password. Sign out when finished.
The form uses the existing SHA-256 Digest verifier, without requiring
Web Crypto's secure-context API on private-LAN HTTP. Marcus's SPE driver
is separate. Automated mobile Chromium and WebKit login checks passed; physical iPhone/Safari confirmation is still required.

HTTP Digest authenticates the client but does not encrypt traffic or
verify the server. Use only an isolated trusted LAN or an encrypted
VPN such as Tailscale. Never forward the ports to the Internet. Do not
reuse an important password. The old HTTPS proof mode remains supported
for existing accounts, but is not needed for new username/password setup.

### Single Live amplifier — remembered ordinary controls (Test 7)

With the enrolled amplifier connected, configure a browser username/password,
then locally tick **Remember browser control for enrolled USB amplifier**.
This restores ordinary authenticated browser keys after an explicit power
cycle/reconnect or server restart, only after the same unique USB identity
and model have fresh verified status. Uncheck to revoke. No saved permission
applies to a different amplifier, duplicate USB identity, or LAN connection.
The separately approved **Also permit SmartSDR TCP control from selected client IP**
offers a second confirmation to remember that exact IP on the same enrolled
amplifier; an IP change does not inherit the grant. Raw TCP remains unencrypted
and has no login; never port-forward.

In the single Live browser view, the LCD is the actual validated 8×40 text
mirror with cursor highlights. Locally enable **Allow browser LCD menu keys**
to make SET / CAT / Prev / Next available when the LCD is current and the
amp is in RX. A changed/unavailable screen rejects the key. Close the local
Amp menu before browser operation. No direct TUNE, bypass, firmware editor,
protection override or automatic menu sequence is provided. A menu can
change station configuration; confirm the physical screen and safe station
configuration before changing settings.

Single Live ordinary keys now follow the local Live panel policy, including
a user-confirmed Operate request in Standby RX with the reported S/N SWR
warning. Actual alarms still prohibit Operate, TX blocks keys, and power-off
still requires clear Standby RX. Dual-amplifier behavior is unchanged.
The browser now states why controls are unavailable. In 5.2.2 the panel remains in place after a command; controls remain locked and potentially stale readings are hidden until fresh status is received.

### USB wake and automatic connection

For an existing installation, power on manually once, connect the direct
USB amplifier, wait for valid live status, then disconnect. ExpertRF
remembers its unique USB VID/PID/serial and detected model locally. On a
later startup the matched port is selected and **USB Power on** becomes
available when no worker owns the port. A device without a stable unique
USB identity requires fresh session verification; a reused COM number
is not sufficient. The actual wake pulse is unchanged from the physical
2K-FA test. Disable RF drive and PTT, ensure mains on and front panel off,
then explicitly confirm the wake. Never retry an uncertain wake blindly.

In Live → Remote, select **Enroll current verified USB amplifier** while
connected. Save opt-in Auto start server and Auto reconnect USB; automatic
retries request only status, never a wake or off command. For browser
Connect / Power on / Power off use a configured account and explicitly
authorize lifecycle commands locally. Power off requires fresh clear
Standby RX; outcome must be checked physically. Manual disconnect or
power off pauses automatic reconnection. Raw SPE TCP cannot issue these
power commands. Headless Pi preview is single amplifier only.

## Marcus Roskosch SmartSDR for iOS / Mac

The official SmartSDR manual documents the SPE Expert type (1.3K-FA,
1.5K-FA and 2K-FA) via a raw TCP serial-to-LAN adapter:
https://documents.roskosch.de/smartsdr-ios/index.html#amplifier
https://documents.roskosch.de/smartsdr-mac/index.html#amplifier

Enter the SmartSDR device's specific LAN or VPN IPv4 address in the
optional SmartSDR client field in ExpertRF. The Live view opens one source-IP-restricted TCP listener (default 4001). Dual USB also offers a second listener (default 4002).
In SmartSDR choose Tools → Amplifier → SPE Expert → Network (TCP).
Enter the ExpertRF host IP and **4001** for A or **4002** for B.
Open the panel and connect. If you customised the port, use the number shown on the station. Select the matching single port in SmartSDR.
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
warning/alarm and RX/TX checks remain authoritative. No remote PTT, tune, firmware editor or protection bypass. USB wake and power-off are separately authorized lifecycle actions, never ordinary controls. Disconnect
does not automatically switch amplifier mode or guarantee RF shutdown.

## Validation

Loopback HTTP and TCP integration checks exercise real in-memory SPE
workers, token gating, independent control, exact status reply frames,
raw peer filtering, cancellation, replay protection and stalled owner
fail-closed behavior. Native desktop/packaging tests are run via the
development-only GitHub workflow. No physical amp or actual SmartSDR
client was connected during these automated checks.
