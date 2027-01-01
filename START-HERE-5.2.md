# M9XDT ExpertRF 5.2.2 (browser scroll test)

Test build retaining the dashboard scroll position after remote amplifier commands. Keep the previous
[v5.2.0 package](https://github.com/Craig-M-M9XDT/ExpertRF/releases/tag/v5.2.0) in a separate folder.
No amplifier firmware change is needed.

## Preview the amplifier meters

With the amplifier disconnected, open **Settings → Front panel**. Tick
**Preview meters**, choose a model and level, then select **Done**. Tick
**Standby** to see the radio's drive meter. Set **Standby / bypass RF scale** to
**100 W** or **200 W**. The default **Auto** follows the panel, normally
200 W and 50 W for smaller modern units reporting band 11. This setting
is saved locally and only affects the display. Operate still follows the
amplifier model and level. Try
Analogue, Segmented bars and RAG fade. Preview figures are simulated.
When connected, ExpertRF uses the reported model, band and level. The scale
endpoints are display markings only. An over-range reading keeps its number.
Set the temperature unit to match the panel. Modern status does not include
the unit. The original 1K-FA is always shown in °C.

## Before connecting

Stop any older station server and close other applications holding the serial
port. Keep an operator at the equipment with RF drive and PTT inhibited.
Use an isolated trusted network or an encrypted VPN. Never forward the browser
or amplifier ports to the Internet. A browser login does not encrypt HTTP or
the separate SmartSDR TCP connection.

## Check one amplifier

1. In **Live amplifier**, connect normally and verify the model and Standby/RX on both screens. Check the model limits below before enabling keys.
2. Open **Remote…**. Leave the address at 127.0.0.1 for a local check, the browser port at 8787 and the SmartSDR peer blank. Review any restored Test 7 permissions before starting.
3. Start the server. Open the displayed URL on the station computer. Use the temporary token or the existing account. Check status first. A new installation starts with controls disabled.
4. To use a regular sign-in, stop the server and choose **Configure browser login**. Choose a unique long passphrase. Changing or removing the account resets saved single-amplifier control and power permissions. Restart the server and sign in using the ExpertRF form. If upgrading from 5.2.0, keep the existing login and permissions; there is no need to reconfigure or re-enrol. Sign out when finished.
5. Only after verifying the USB amplifier locally, enrol it and opt into the permissions you need. Browser control, LCD navigation, SmartSDR control and power actions have separate approvals. The SmartSDR listener accepts a specific client IP and does not use browser credentials.
6. Check that Disconnect clears readings. Sign in again. Stop the local server and verify that the old session cannot control the amplifier. A lost connection does not switch off RF or put the amplifier into Standby.

## What to confirm during physical verification

Record the OS, amplifier model, firmware, browser and transport. Compare the
LCD and readings with the panel. With an operator present, confirm a single
approved key has one effect. Check permissions after an ordinary reconnect
and a locally supervised power cycle. Verify that fresh status is required,
and that revoking control prevents further actions. Do not repeat a command
if its outcome is unclear. Never include a token, password or login file in
a report.

Independent remote control covers the 1.3K-FA, 1.5K-FA, 2K-FA and both confirmed Taurus models. The 1.5K Taurus uses the normal model and state checks. On the 1.0K Taurus (`10T`), use Display and separately authorised Live browser LCD navigation in Standby/RX only. RF switching and remote power are disabled on that model. The ambiguous `10K` identity stays monitor-only. The original 1K-FA is excluded. Taurus USB wake remains local and experimental. Paired actions remain limited to the three FA models. Hardware confirmation is pending.
macOS builds are ad hoc signed. The Windows package has no publisher signature.
For rollback, stop Remote, exit the release, and launch the previous
package. Keep any local backup of settings private. Review permissions
before restarting a remote service.

See REMOTE-PREVIEW.md in this package for connection details and limits.

## Support ExpertRF development

ExpertRF is developed independently by Craig Magee (M9XDT). If you find the software useful and would like to support ongoing development, testing and documentation, voluntary donations are welcome.

**[Donate via PayPal](https://paypal.me/CraigM9XDT)**

Donations are entirely optional and are not required to use ExpertRF. Thank you for your support. 73, M9XDT.
