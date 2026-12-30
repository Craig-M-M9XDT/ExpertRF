# M9XDT AmpSuite v5.2.0-rc1

This development branch tests single-amplifier remote operation and sign-in. Read the [candidate guide](START-HERE-5.2.md) and [remote settings](docs/REMOTE-PREVIEW.md) before testing. Physical verification is pending.

## Published version

**[Download v5.1.1 for Windows, macOS and Linux](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/tag/v5.1.1)** Â· [v5.1.1 release notes](RELEASE-5.1.1.md) Â· [Model test results](docs/VERIFICATION.md)

**Taurus connection fix.** AmpSuite now accepts both 75-byte and 76-byte status replies from the 1.5K Taurus (`15T`) and 1.0K Taurus (`10T`). The extra byte must be a comma immediately after the two checksum bytes. This change was tested with simulated Taurus replies. Hardware confirmation is pending.

For a direct connection, close SPE Term, power on the amp manually in Standby/RX and select **Settings â†’ Connection â†’ USB / serial**. On an Apple Silicon Mac use the arm64 build and select the amplifierâ€™s `/dev/cu.*` device. If the connection fails, use **Settings â†’ Status diagnostics â†’ Export status report**. No amplifier firmware update is needed.

Direct **USB Power on** is available for previously identified 1.3K-FA, 1.5K-FA, 2K-FA, 1.5K-Taurus and 1.0K-Taurus (confirmed 10T only). Taurus wake is experimental; SPE documents USB remote power but the exact pulse is not yet hardware-verified. Connect once to identify the amp, switch it off (Power off where supported, otherwise physically), then select USB Power on and confirm unchanged direct USB, rear mains ON, front panel OFF and RF/PTT inhibited. The app sends one pulse and requires fresh checksum-valid status from the same model. No wake for startup, ordinary Connect, LAN, original 1K-FA RS-232 or ambiguous ID 10K. Standalone physical test: 2K-FA; community evidence: 1.3K-FA, 1.5K-FA and 2K-FA. Integrated physical verification remains pending. The [previous v5.1 packages](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/tag/v5.1) remain available for rollback.

The Releases tab has been removed. The editor uses an internal index to recognise local packages. Native packages include the M9XDT RF meter icon. Original 1K-FA support and offline firmware editing remain experimental.

**Download history:** 362 recorded Windows build downloads (431 uploaded asset downloads including checksums) as of 27 December 2026, before release cleanup. [Archived per-version download statistics](RELEASE-DOWNLOAD-HISTORY.md). These counts are not unique installations.

Based on v4.8.5 diagnostics. v5.0 introduces a persistent legacy parser, status-family identification, structured CAT report logging and a bounded passive-first connection. It also adds bounded status recovery, command-stage diagnostics and a longer transaction watchdog without extending valid telemetry lifetime. v5.0.1 restores ordinary modern-protocol control access in RX during alarms and mirrors the TUNE indicator from LCD replies. Synthetic tests do not prove physical communication on the original 1K-FA; hardware testing is still required.

### v5.0.6 â€” alarm history across modern models and Settings cleanup

The new alarm-history action is firmware-traced for PK1 (2K-FA), PK2 (1.3K-FA), PK3 (1.5K-FA), PK4 (1.5K-Taurus) and PK5 (1.0K-Taurus with the confirmed `10T` wire identity). It continues to require Standby/RX, a validated history screen and no active alarm. The original 1K-FA uses a different protocol; the chord is not enabled there. The ambiguous `10K` identity remains monitor-only. PK5 menu navigation is enabled only in Standby/RX; RF controls remain restricted. No command to clear the 2K-FA's retained SWR warning without restart has been verified. Clearing the stored history never masks the received warning or alarm codes.

Status diagnostics are now embedded in Settings; the dashboard retains its live warning/alarm descriptions and SWR meters. The monitor's ATU/filter lookup tab is removed; manual table lookup remains in the firmware editor. No hardware validation beyond the 2K-FA v5.0.5 history-clear result has been reported.

### v5.0.5 â€” 2K-FA alarm-log clear (experimental)

In the Amp menu, select SET â†’ ALARMS LOG while the 2K-FA is in Standby/RX. With a fresh, validated LCD showing that history page and the clear-history chord, **Clear alarm log** is available if the amplifier reports no active alarm. Confirm the permanent deletion of stored history. One firmware-traced internal key is sent; the action is not retried after an uncertain reply. AmpSuite checks for BUFFER EMPTY and refreshes the actual status. The button is for history only, not active warnings or protection; a retained S / N can remain after clearing the log. Other models and physical-LCD-only mode are not enabled for this experimental action. No firmware update is required. The raw status diagnostics, dashboard and v5.0.4 TUNE/OPERATE behaviour remain unchanged. Physical testing is still required.

### v5.0.4 â€” OPERATE with an antenna SWR warning

Based on v5.0.3. A reported S / N (antenna SWR warning / no alarm) no longer greys out OPERATE in Standby/RX. The existing explicit readiness confirmation also identifies the reported warning. Verify the antenna, acceptable SWR and readiness before confirming. AmpSuite sends one documented Standby/Operate key (0x0D) and reads back the actual mode. Fresh status, the confirmed antenna/selection, RX and no alarm remain mandatory; other warning codes continue to block entering Operate. No PTT, automatic transition, alarm clear or override of amplifier protection is sent. All reported warning/ alarm codes remain visible and the raw status diagnostics, TUNE behavior and dashboard are unchanged.

### v5.0.3 â€” direct front-panel TUNE

Based on v5.0.2. In Standby/RX, one click queues one documented TUNE key (0x09), with no modal confirmation, automatic mode change or PTT. Reported warnings, including S / N (antenna SWR warning / no alarm), do not block this key. Genuine alarms remain displayed; the app still checks fresh Standby/RX, model, antenna, ATU state and known setup-page context. The TUNE indicator follows validated LCD replies, not the key acknowledgement. No synthetic warning is generated if the lamp is not seen. The previous SWR dashboard and full raw status diagnostics are unchanged.

### Raw status diagnostics (modern USB/serial and compatible LAN)

The dashboard keeps the raw WARN/ALARM code pair and shows both documented descriptions. Choose **App settings â†’ Status diagnostics** to see the latest received frame, byte count, UTC timestamp, parser result, received and calculated checksum, exact warning/alarm bytes, full HEX and printable ASCII. **Export status reportâ€¦** saves the latest 600 captured status exchanges in a local text report, including rejected responses and the before/after warning codes. Copy latest copies the currently captured sample. No extra queries, control keys, or alarm clears are sent by the diagnostic.

For example, S / N is an antenna SWR warning / no alarm according to [SPEâ€™s application programmer guide, pp. 9â€“10](https://www.spetlc.com/images/download/SPE_Application_Programmers_Guide.pdf). Clearing the stored alarm log may not change the live warning field; the capture shows whether the status bytes actually change. Unknown codes are explicitly identified; invalid frames are not used to infer a clear alarm.

The diagnostic also shows the two separate SWR fields, including raw ASCII and zero-based byte offsets: ATU SWR (33â€“37) is taken before the ATU; antenna SWR (39â€“43) is taken on the antenna side. In RX these fields are reported values, not live RF measurements. The upper-right dashboard area is split into two compact horizontal SWR meters: antenna SWR on top and ATU SWR below. They show independent reported TX values, not computed estimates; unavailable, invalid or RX values show a dash. Antenna SWR still requires physical validation. Original 1K-FA uses its existing separate binary diagnostic report, not these offsets.

### Original 1K-FA connection diagnostic

1. Close the official Expert Console and all other serial clients. With the radio in receive, power the amplifier on manually and leave it in Standby. Use the documented straight-through, data-only RS-232 connection (pins 2, 3 and 5; isolate DTR pin 4). Opening an adapter may momentarily assert DTR, even when the software requests DTR off.
2. In **App settings â†’ Connection**, select **Original 1K-FA RS-232**, the known working COM port (e.g. COM1), and **Auto (listen, then poll)**. Press **Done â†’ Connect**. Confirm the manual-power and cable warning.
3. Auto listens first. An existing stream is monitored without sending anything. If silent, Auto sends one RCU OFF status request. Invalid incoming data or a failed probe stops the connection rather than silently escalating. **Poll (RCU OFF)** or **Stream (RCU ON)** can be selected explicitly while disconnected.
4. Poll mode retains the previously limited, fresh-status-checked legacy keys. Continuous stream mode is **monitoring only** and sends no front-panel keys. On disconnect, the application attempts RCU OFF only for a stream it explicitly started. A pre-existing stream is left alone. For an established session, a missing or rejected reply triggers at most one read-only status recovery on the same port. No control key is repeated. Stale telemetry is cleared while waiting; a second failure or serial I/O error requires manual reconnect.
5. If connection succeeds or fails, return to **App settings â†’ Connection â†’ Export RS-232 diagnostic reportâ€¦**. Save the text file and review it before sharing. It contains the selected COM port, requested serial settings, timestamped TX/RX hex bytes, replies (including rejected frames, ACK/NAK, checksums, family, CAT reports and timeout results), and port-open errors. The report stays local until explicitly shared. The bounded log preserves the first 40 records and the most recent 900; export before starting another legacy session.

For legacy connection testing, please supply the amplifier hardware series and installed firmware version alongside the report. No firmware update is needed.

- **Original Expert 1K-FA:** explicitly select Original 1K-FA RS-232, 9600 baud 8N1. Both documented 35-byte binary status revisions are implemented. Power the amp on manually and use a data-only RS-232 cable with DTR (pin 4) disconnected. Confirm the correct cable against the SPE manuals. Opening a serial adapter can momentarily assert DTR; AmpSuite does not provide remote power-on for this original 1K-FA transport.
- **Original 1K-FA experimental controls:** monitoring, input, antenna, band, power-level, display and Standby / Operate keys. Commands require fresh validated RX/home status. No automatic tuner, manual L/C, remote OFF, backlight, LCD mirror or menu controls on the legacy protocol until equivalent model-specific checks are verified on hardware. SWR is available in Standby TX only; in Operate the corresponding protocol word is gain, not ATU SWR. Standby power is exciter drive. Legacy temperature is normalized to Celsius.
- **1.3K-FA, 1.5K-FA and 2K-FA** accept standard 75-byte status and 76-byte replies with a comma after the checksum over modern USB / serial or a compatible LAN-UNIT.
- **1.5K-Taurus** uses the `15T` identity. Simulated 75-byte and 76-byte replies passed.
- **1.0K-Taurus** uses the `10T` identity. Simulated 75-byte and 76-byte replies passed. Front-panel controls remain limited to menu and history functions in Standby/RX. The ambiguous `10K` identity remains monitor-only with 75-byte replies.
- No vendor executables or amplifier firmware are included in the Windows package.

References: [SPE original first-series protocol](https://www.spetlc.com/images/download/1K-FA/Expert-Protocol-EN.pdf), [SPE original later-series protocol](https://www.spetlc.com/images/download/1K-FA/EXPERT_Protocol_2.pdf), [SPE modern programmer guide](https://www.spetlc.com/images/download/SPE_Application_Programmers_Guide.pdf), [documented Taurus ID clarification](https://g0rvm.uk/spe-expert-amplifiers-programmers-guide/).

Tests combined offline replay and simulation. No live hardware was connected. Use the original physical controls for unverified functions. Keep the radio in receive during connection and control testing.

---

## Remote power

A powered-down amplifier cannot supply normal telemetry. Remote ON is a different, model- and connection-specific function; The v5.0.8 cross-model patch supports explicit wake on the previously identified direct-USB modern SPE model in the current app session, with Taurus experimental. See [remote power investigation](docs/REMOTE_POWER.md).

## Existing dashboard features

Windows x64 Â· macOS Intel / Apple Silicon Â· Linux x64 Â· Craig Magee, M9XDT

RF Output spans two columns in all three meter layouts. The upper-right window has antenna SWR above ATU SWR, each a compact horizontal bar and numeric reading. PA voltage, PA current and temperature share the lower row. Both SWR readings are sourced independently from reported telemetry; original 1K-FA does not report antenna-side SWR.

Select **RAG fade** in the Meter layout menu for a continuous green-to-amber-to-red RF power bar and large readouts. The colours indicate relative display scale only, not safe power limits.

To see the layout without a connection, open **App settings â†’ Front panel**, turn on **Preview meters** and press **Done**.

Use the dashboard to send the front-panel TUNE key, open the amplifierâ€™s CAT and antenna menus, and watch the power meter follow the reported power level. All three meter layouts have adjustable motion and return speed after TX.

The portable native packages include Python, Tk, Pillow and pySerial. No amplifier firmware update is needed. The Windows and Linux executables are unsigned and the macOS application is not Developer ID-notarised. See [platform installation instructions](START-HERE-5.1.1.md).

## Set up CAT or antenna assignments on a 2K-FA

1. Close SPE Term and older AmpSuite windows. Extract the package to a new folder and launch AmpSuite as described in [START-HERE-5.1.1.md](START-HERE-5.1.1.md). Click the intro to skip it.
2. Leave the radio in receive and the amp in standby. Choose **App settings â†’ Connection â†’ USB / serial**, select the ampâ€™s COM port, press **Done** and **Connect**. F10 also opens the app navigation.
3. Check that **2K-FA**, **Standby**, **RX** and the intended **INPUT** agree with the amplifier. Check the warning and alarm fields. A reported alarm does not block ordinary menu navigation. TUNE and entering Operate remain separate checked actions.
4. Open **Amp menu**. This reads the display without sending a setup key. Compare the screen with your amplifier before making a change. If it is missing or differs, the normal SET/navigation keys remain available in RX, including during alarms. The LCD read retries automatically. Watch the physical display before making settings changes; tick **Iâ€™m watching the ampâ€™s own LCD** to stop menu mirror requests.
5. Press **SET** once to enter setup. Use **Prev** and **Next** to highlight **CAT** or **ANTENNA**, then press **SET** to open the selected item. The separate **CAT info** key shows the current CAT information. The main dashboardâ€™s **Antenna** key cycles the assigned antennas.
6. Follow the amplifierâ€™s prompts for that input. Use **SET** to confirm and choose **SAVE** or **EXIT** as shown. Verify the result on the front panel. Some settings change immediately. Closing the window sends no key and does not save, exit or undo amplifier changes.

The amplifier controls its own menu order. A key acknowledgement only confirms receipt. If the connection drops during a change, check the physical display before pressing another key. **Read LCD** requests a fresh screen. The experimental LCD mirror shows text and selection highlights. Custom artwork and some symbols may be missing.

## Front-panel TUNE on the 2K-FA

1. Keep the radio in receive. Check the input, band and TX antenna. Exit SET or Manual Tune **on the amplifier** so its main screen is visible. The LCD viewer can stay open.
2. Select Standby, then click **TUNE** on the dashboard or in the viewer. One click sends one documented SPE TUNE key, with no confirmation dialog and no automatic mode change or PTT. The amplifier decides how to respond.
3. Warning codes, including antenna SWR, do not prevent TUNE. A reported alarm, TX, bypassed ATU or missing antenna still prevents automatic matching. Check the correct antenna selection and never use the internal tuner with another tuner. On a tunable antenna, follow the amplifier's own front-panel procedure.
4. AmpSuite mirrors the TUNE flag from checksum-valid LCD replies, including physical key presses. **TUNE acknowledged** confirms receipt only. **TUNE light ON/OFF** reports the actual indicator. A missing or unlit lamp does not manufacture a warning or imply success. All amplifier-reported warnings and alarms remain visible. Follow [SPEâ€™s procedure in section 11.1(d)](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.3.0.pdf#page=30).

**Bypass** is a separate action inside SET â†’ ANTENNA. It toggles the b marker for the highlighted entry. Leave the internal ATU bypassed when using an external tuner. Follow the amplifierâ€™s prompts to save and exit. Never press the front-panel TUNE command on a setup page.

## Amplifier LCD backlight

With the amplifier connected and the radio in receive, open **App settings â†’ Front panel**. Select **Light on** or **Light off**. These buttons work independently of the Amp menu window. Each press sends a single backlight command.

**Acknowledged** means the amplifier received the request. Its status report does not include brightness, so check the physical screen. If the reply is missing or mismatched, **unconfirmed** appears. AmpSuite keeps monitoring only if it can read valid status again.

If the 2K-FA screen is still dark, select **Amp menuâ€¦** beside the buttons. In Standby and RX, use **SET**, then **Prev** or **Next** to select **DISPLAY** and press **SET**. Check the backlight and contrast as described in [SPEâ€™s 2K-FA manual, page 28](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.3.0.pdf#page=28). The shortcut opens the viewer and leaves the settings unchanged.

## Power and telemetry meters

To try the meters without any equipment, go to **Settings â†’ Front panel**, tick **Preview meters**, choose the amplifier and power setting, then select **Done**. The preview stays offline. Connecting disables it. In live use, the received status selects the scale in all three layouts, for Instant, AVG and sample peak. Changing amplifier, band, mode or level clears the RF sample history.

The table gives the **last mark on each output dial in Operate, in watts**, with four equal intervals from zero. RF below full scale stays proportional. The number keeps the reported value even when a pointer reaches the end stop. Display endpoints and colours do not set amplifier output or change protection.

| SPE Expert model | LOW | MID | MAX | HALF | FULL | PA current |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.3K-FA, including series 1â€“3 | 500 | 1,000 | 1,500 | â€” | â€” | 0â€“50 A |
| 1.3K-FA reporting 4 m (band 11) | 200 | 400 | 800 | â€” | â€” | 0â€“50 A |
| 1.5K-FA | 500 | 1,000 | 1,600 | â€” | â€” | 0â€“50 A |
| 1.5K-Taurus | 500 | 1,000 | 1,600 | â€” | â€” | 0â€“50 A |
| 2K-FA | 600 | 1,200 | 2,400 | â€” | â€” | 0â€“80 A |
| 1.0K-Taurus (10T) | â€” | â€” | â€” | 500 | 1,000 | 0â€“50 A |
| Original 1K-FA | â€” | â€” | â€” | 600 | 1,200 | 0â€“50 A |

- **Standby.** The selected power level remains visible. Choose **Settings â†’ Front panel â†’ Standby scale**. The saved choice applies to the desktop and browser. **Auto** follows the panel, normally 200 W or 50 W for smaller modern units reporting band 11. Choose **100 W** or **200 W** for a fixed drive scale. A reading of 60 W occupies 60% or 30% of those scales. A reading above 100 W stays visible even on the smaller scale. Operate always uses the output scale above. Tick **Standby** in the offline preview to check drive mode.
- **Series and ratings.** The modern status reply gives a model and level without a hardware series. For example, early 1.3K-FA manuals list 450/800 W for Low/Mid and later ones list 500/900 W. Their meter faces both end at 500/1,000 W. AmpSuite uses shared markings where confirmed across samples. Never use a meter endpoint as a drive target.
- **Two-level models.** The PK5 sample associates L and M with Half and Full. Confirm this against the physical Taurus. An unexpected H retains its raw label. An unidentified 10K stays on a neutral 1,000 W face with the raw level. Original 1K-FA uses its own protocol, including a 200 W drive face in Standby and a single Standby SWR reading. Its gain field never supplies antenna SWR.
- **Voltage and SWR.** PA voltage uses the panel's 0â€“60 V scale. ATU-side SWR uses a closer 1â€“3 view and antenna SWR uses 1â€“5. SWR is independent on each side and is blank during RX. A missing or invalid reading stays blank. Where available the 2K-FA shows upper heatsink, lower heatsink and combiner temperatures separately.
- **Temperature.** Set the same unit as the amplifier under **Front panel**. Modern frames lack a unit flag. As reported shows the raw value on a 0â€“120Â° display. The 1.3K and 1.5K FA ranges are 0â€“120 Â°C or 32â€“248 Â°F to leave room for series differences. Other modern models use 0â€“100 Â°C or 32â€“212 Â°F. Selecting a unit labels the received number. The original 1K-FA decoder already converts to Celsius.

Meter markings were compared with available PK1â€“PK5 display tables and SPE documentation. Taurus mapping and actual output still need checking on equipment. See SPE's [status fields](https://www.spetlc.com/images/download/SPE_Application_Programmers_Guide.pdf#page=9), [first series](https://www.spetlc.com/images/download/1.3K-FA/EXPERT_1%203K-FA-EN-rev.1.1.pdf), [second series](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.2.1.Second.Series.pdf), [third series](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.3.2.Third.Series.pdf), [1.5K-FA](https://www.spetlc.com/images/download/1.5K-FA/User.Manual.EXPERT.1.5K-FA-EN-rev.3.2.Third.Series.pdf), [2K-FA](https://www.spetlc.com/en/products/expert-2k-fa-uk.html), [1.5K-Taurus](https://www.spetlc.com/en/products/expert-1-5k-taurus-uk.html), [1.0K-Taurus](https://www.spetlc.com/en/products/expert-1-0k-taurus-uk.html) and [original 1K-FA](https://www.spetlc.com/images/download/1K-FA/serie3/EXPERT1K-FA-EN-rev.3.2.pdf#page=68).

## Smoother meters

Select **App settings â†’ Front panel â†’ Meter motion**. The default targets 60 FPS. Choose 30 FPS for lighter rendering or Instant to remove interpolation. **Preview meters** animates simulated readings while disconnected. No controls are enabled by the preview.

**App settings â†’ Front panel â†’ Return after TX** defaults to Gentle (1.2 s). Choose Quick (0.6 s), Slow (2 s) or Instant. Instant meter motion disables this effect. On return to RX the needles and bars settle while the numbers and mode update immediately. Missing SWR and PA readings show a dash. Temperature stays live. A new transmission, an alarm or a lost connection cancels the return.

Only the visual meter positions are smoothed. The numbers and operating state update with the latest received sample or the selected RF statistic. The normal status cadence is about five requests per second. Responsive direct USB TX on selected modern models can target eight requests per second, with the original cadence retained for RX, LAN, legacy, alarms and slower links. Actual timing depends on the PC, the link and the amplifier. The LCD is requested periodically to track the TUNE indicator and more frequently while the menu is open; unsuccessful reads are retried with backoff. The display scale for temperature should match the amplifierâ€™s setting.

The complete M9XDT intro plays in eight seconds on startup. Esc, Enter or Space skips it. **About â†’ Replay M9XDT intro** plays it again. The command-line option `--no-intro` opens the dashboard directly.

## Check a package

1. Press **F10 â†’ Firmware â†’ Open firmware**. Select an original PK1â€“PK5 or a ZIP. The collection picker includes PKs inside one further level of ZIPs. Extract RARs separately. Keep a backup of the original.
2. Check the package, model, hardware series and revision yourself. **KNOWN** means the package matches a normalised reference profile. **AUTO** means the program located a recognised layout without a full reference match. The June 2026 PK2 and PK3 contents are byte-identical. Filenames alone cannot identify the amplifier.
3. The header shows the CAT and operating table offsets within their respective banks. Enter whole kHz in **Table lookup** to see the CAT ID, operating band, tuner slot and filter ID. This uses the last validated values. It cannot measure physical relays, tuning memories or transmission permission. Multiple matches remain visible.
4. Press **Apply continuous HF preset** for the standard preset or enter your own edges and validate them. The separate 11 m split preset has been removed. Only the loaded copy changes; previously saved packages are not rewritten.
5. Check the displayed edges. Use **Export diagnostics** to record the last validated table set as JSON. The firmware editor retains its table lookup and diagnostic JSON export.
6. **Save as new package** requires a new filename with the same extension. The app verifies the encoded rows, package checksums and unchanged bytes, then reopens the result. It will not replace an existing file.

### Standard preset

The standard preset keeps matching CAT and operating boundaries. There is no longer a separate 11 m split preset in the editor. Previously saved packages can still be inspected normally.

When new edges no longer fit the original slot widths, the standard editor redistributes the affected band's frequency intervals across its existing slots. The slot and filter identifiers stay unchanged. The 2011 PK1 lacks a 60 m entry. That row is disabled. Three specific early experimental copies share 26.000 MHz between two bands. For these, the editor offers an optional in-memory repair moving the two 10 m lower edges to 26.001 MHz. Declining keeps them read-only.

## What is covered

The editor checks PK framing, block markers, sums, a single supported CAT and operating table, every row header, the table ending and the frequency ranges. It checks that a rebuild without edits produces identical bytes. It can recognise compatible revisions at changed offsets or package sizes. Unknown layouts and ambiguous candidates remain read-only. Only frequency and hold fields plus the additive package sums are writable. The program does not edit power, mode or fan settings or establish whether separate transmit conditions will permit operation.

AmpSuite supports live monitoring and controls separately from offline package editing. It does not read back or flash the amplifier's firmware. Use the manufacturerâ€™s procedures for model-specific update support. Never infer amplifier acceptance or suitability from a successful file check.

## Live amplifier

Press F10 or move the pointer to the top edge for the menu. Use F11 for full screen. Under **Settings â†’ Connection**, explicitly select the USB serial device (COM on Windows, /dev/cu.* on macOS, /dev/ttyUSB* or /dev/ttyACM* on Linux), or enter a compatible SPE LAN-UNIT address. Close Settings and press **Connect**. Use one control client at a time. The connection is optional for file editing.

**Settings â†’ Front panel** includes the offline meter preview, analogue, segmented and RAG fade views, meter colours and background. Preview readings do not enable controls. The former live-monitor ATU / filter segments tab (including its local rigctld follow and CSV export) is removed. The firmware editor retains manual table lookup. Slot and filter IDs belong to the user-selected file. They do not confirm that the connected amp is running it. The 1.3K-FA V1 USB connection fix was confirmed working by a user on 21 December 2026. A 2K-FA operator confirmed live display in v4.8.1 and the front-panel TUNE fix during v4.8.2 testing. Verify menu selections and saved settings on the physical display. Both the standard 75-byte format and the 76-byte variants for the 1.3K-FA and 2K-FA retain checksum validation.

[Predistortion notes](docs/PREDISTORTION.md) Â· [Support Craig via PayPal](https://paypal.me/CraigM9XDT)

## Build from source

Use Python 3.12 with Tk and install Pillow and pySerial on your platform. The [native release workflow](.github/workflows/release-v5.1.yml) documents packaging and smoke tests. On Windows, Run **Build_Editor_Windows.cmd** from the extracted source folder to install the build dependencies and create a single executable in **dist**. To use the custom icon when running from source, run `py -3.12 generate_app_icon.py` once. With Pillow and pySerial installed, you can also run `py -3.12 spe_firmware_editor.py` directly. Run `py -3.12 -m unittest discover -v` on a desktop. Tests needing private firmware skip when no fixture directory is provided. See the verification report for the optional environment variables.

## Experimental use

Use at your own risk. The editor is provided without warranty. To the extent permitted by law, the creator accepts no liability for loss or damage arising from its use. Nothing in this notice excludes liability that cannot lawfully be excluded.

Copyright Â© 2026 Craig Magee (M9XDT). All rights reserved in the original M9XDT application and branding. This is an independent project. SPE firmware, software and marks belong to their respective owners. See [LICENSE](LICENSE).
