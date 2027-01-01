# ExpertRF Headless — Raspberry Pi single-amplifier development preview

Raspberry Pi OS with Python 3, pySerial and python3-zeroconf. No desktop, no
Tk, no firmware editor. Single direct SPE USB amplifier (1.3K-FA, 1.5K-FA,
2K-FA, 1.5K Taurus or 1.0K Taurus). The 1.0K Taurus (10T) supports Display only in Standby/RX here. Taurus remote USB wake is disabled. The original 1K-FA and ambiguous 10K identities cannot be enrolled. Hardware tests are pending.

## Install and first test
1. Extract the package into a folder owned by your normal Pi user, e.g.
   `~/ampsuite-headless`. In that folder:
   ```
   sudo apt update
   sudo apt install python3-serial python3-zeroconf
   sudo usermod -aG dialout "$USER"
   ```
   Log out and back in for the group membership. No root service.
2. Connect the **amplifier's own USB port**, manually turn it on, put it
   in Standby RX, and disable RF drive/PTT. Close competing serial clients.
   ```
   python3 ampsuite_headless.py list-usb
   python3 ampsuite_headless.py enroll A /dev/ttyUSB0 --confirm-direct-usb
   python3 ampsuite_headless.py configure-login
   ```
   Replace /dev/ttyUSB0 with the actual port. Enrollment checks real SPE
   status and records a unique USB VID/PID/serial. Subsequent discovery
   follows that identity even if the tty number changes. Unknown serial
   devices are never probed. Use a unique passphrase of at least 15 characters. The supported range is 4–128 printable ASCII characters.
   Short passwords are easy to guess; trusted LAN or VPN only. No PEM files.
3. Start read-only:
   ```
   python3 ampsuite_headless.py serve
   ```
   To choose the browser drive scale, add `--standby-scale 100` or
   `--standby-scale 200` to the serve command. The default `auto` follows
   the panel. The choice affects Standby readings only. It sends no command.

   The server prints its selected private IPv4 URL (default port 8787)
   and advertises _ampsuite._tcp.local using DNS-SD on the selected interface.
   Open the printed URL from a browser; its ExpertRF sign-in form requests the
   username/password. If auto address selection is ambiguous, use
   `serve --bind 192.168.3.61` with the actual Pi IPv4 address.
4. To opt into manual browser power operations, stop the process and use:
   ```
   python3 ampsuite_headless.py serve --allow-controls --allow-power
   ```
   Optional Marcus SmartSDR raw TCP monitor: add `--peer PHONE_IP`.
   The raw port defaults to 4001; `--allow-raw-control` additionally
   enables limited ordinary controls only after `--allow-controls`.
   Raw TCP never enables wake or off.
5. To stop, press Ctrl+C. Disconnect and reconnect USB to test automatic
   status recovery. Never automatically wake, switch off, or replay a key.
   Connect, Power On, Power Off are explicit authenticated browser actions.
   Off requires clear Standby RX. The interface reports command status,
   not independently measured mains state. Verify uncertain outcomes
   before pressing another button. Disable RF/PTT for initial tests.

For unattended boot, after validating manually, install the provided
systemd **user service**:
```
mkdir -p ~/.config/systemd/user
cp ampsuite-headless.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ampsuite-headless
journalctl --user -u ampsuite-headless -f
```
The default service is read-only and expects the folder ~/ampsuite-headless.
Edit the service locally to add command options only after testing.
If you want it to start without login, use `sudo loginctl enable-linger "$USER"`.
Only use trusted isolated LAN or encrypted VPN. HTTP Digest does not send
the password but does not encrypt telemetry/sessions. The saved verifier is
sensitive. Restrict the local configuration folder to your account. No
public port forwarding. mDNS is LAN scoped and may not traverse VPNs.
