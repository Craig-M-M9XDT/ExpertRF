# M9XDT AmpSuite v5.0.6

**[Download AmpSuite v5.0.6 for Windows x64](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/download/v5.0.6/M9XDT-AmpSuite-v5.0.6-Windows-x64.zip)** · [Release notes and checksum](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/tag/v5.0.6)

Current build on main: multi-model alarm-history clear and Settings cleanup. Original 1K-FA support and firmware editing remain experimental. Simulated tests and Windows startup verification do not establish hardware compatibility; additional physical model testing remains necessary.

**Download history:** 362 recorded Windows build downloads (431 uploaded asset downloads including checksums) as of 27 December 2026, before release cleanup. [Archived per-version download statistics](RELEASE-DOWNLOAD-HISTORY.md). These counts are not unique installations.

Based on v4.8.5 diagnostics. v5.0 introduces a persistent legacy parser, status-family identification, structured CAT report logging and a bounded passive-first connection. It also adds bounded status recovery, command-stage diagnostics and a longer transaction watchdog without extending valid telemetry lifetime. v5.0.1 restores ordinary modern-protocol control access in RX during alarms and mirrors the TUNE indicator from LCD replies. Synthetic tests do not prove physical communication on the original 1K-FA; hardware testing is still required.

### v5.0.6 — alarm history across modern models and Settings cleanup

The new alarm-history action is firmware-traced for PK1 (2K-FA), PK2 (1.3K-FA), PK3 (1.5K-FA), PK4 (1.5K-Taurus) and PK5 (1.0K-Taurus with the confirmed `10T` wire identity). It continues to require Standby/RX, a validated history screen and no active alarm. The original 1K-FA uses a different protocol; the chord is not enabled there. The ambiguous `10K` identity remains monitor-only. PK5 menu navigation is enabled only in Standby/RX; RF controls remain restricted. No command to clear the 2K-FA's retained SWR warning without restart has been verified. Clearing the stored history never masks the received warning or alarm codes.

Status diagnostics are now embedded in Settings; the dashboard retains its live warning/alarm descriptions and SWR meters. The monitor's ATU/filter lookup tab is removed; manual table lookup remains in the firmware editor. No hardware validation beyond the 2K-FA v5.0.5 history-clear result has been reported.

### v5.0.5 — 2K-FA alarm-log clear (experimental)

In the Amp menu, select SET → ALARMS LOG while the 2K-FA is in Standby/RX. With a fresh, validated LCD showing that history page and the clear-history chord, **Clear alarm log** is available if the amplifier reports no active alarm. Confirm the permanent deletion of stored history. One firmware-traced internal key is sent; the action is not retried after an uncertain reply. AmpSuite checks for BUFFER EMPTY and refreshes the actual status. The button is for history only, not active warnings or protection; a retained S / N can remain after clearing the log. Other models and physical-LCD-only mode are not enabled for this experimental action. No firmware update is required. The raw status diagnostics, dashboard and v5.0.4 TUNE/OPERATE behaviour remain unchanged. Physical testing is still required.

### v5.0.4 — OPERATE with an antenna SWR warning

Based on v5.0.3. A reported S / N (antenna SWR warning / no alarm) no longer greys out OPERATE in Standby/RX. The existing explicit readiness confirmation also identifies the reported warning. Verify the antenna, acceptable SWR and readiness before confirming. AmpSuite sends one documented Standby/Operate key (0x0D) and reads back the actual mode. Fresh status, the confirmed antenna/selection, RX and no alarm remain mandatory; other warning codes continue to block entering Operate. No PTT, automatic transition, alarm clear or override of amplifier protection is sent. All reported warning/ alarm codes remain visible and the raw status diagnostics, TUNE behavior and dashboard are unchanged.

### v5.0.3 — direct front-panel TUNE

Based on v5.0.2. In Standby/RX, one click queues one documented TUNE key (0x09), with no modal confirmation, automatic mode change or PTT. Reported warnings, including S / N (antenna SWR warning / no alarm), do not block this key. Genuine alarms remain displayed; the app still checks fresh Standby/RX, model, antenna, ATU state and known setup-page context. The TUNE indicator follows validated LCD replies, not the key acknowledgement. No synthetic warning is generated if the lamp is not seen. The previous SWR dashboard and full raw status diagnostics are unchanged.

### Raw status diagnostics (modern USB/serial and compatible LAN)

The dashboard keeps the raw WARN/ALARM code pair and shows both documented descriptions. Choose **App settings → Status diagnostics** to see the latest received frame, byte count, UTC timestamp, parser result, received and calculated checksum, exact warning/alarm bytes, full HEX and printable ASCII. **Export status report…** saves the latest 600 captured status exchanges in a local text report, including rejected responses and the before/after warning codes. Copy latest copies the currently captured sample. No extra queries, control keys, or alarm clears are sent by the diagnostic.

For example, S / N is an antenna SWR warning / no alarm according to [SPE’s application programmer guide, pp. 9–10](https://www.spetlc.com/images/download/SPE_Application_Programmers_Guide.pdf). Clearing the stored alarm log may not change the live warning field; the capture shows whether the status bytes actually change. Unknown codes are explicitly identified; invalid frames are not used to infer a clear alarm.

The diagnostic also shows the two separate SWR fields, including raw ASCII and zero-based byte offsets: ATU SWR (33–37) is taken before the ATU; antenna SWR (39–43) is taken on the antenna side. In RX these fields are reported values, not live RF measurements. The upper-right dashboard area is split into two compact horizontal SWR meters: antenna SWR on top and ATU SWR below. They show independent reported TX values, not computed estimates; unavailable, invalid or RX values show a dash. Antenna SWR still requires physical validation. Original 1K-FA uses its existing separate binary diagnostic report, not these offsets.

### Original 1K-FA connection diagnostic

1. Close the official Expert Console and all other serial clients. With the radio in receive, power the amplifier on manually and leave it in Standby. Use the documented straight-through, data-only RS-232 connection (pins 2, 3 and 5; isolate DTR pin 4). Opening an adapter may momentarily assert DTR, even when the software requests DTR off.
2. In **App settings → Connection**, select **Original 1K-FA RS-232**, the known working COM port (e.g. COM1), and **Auto (listen, then poll)**. Press **Done → Connect**. Confirm the manual-power and cable warning.
3. Auto listens first. An existing stream is monitored without sending anything. If silent, Auto sends one RCU OFF status request. Invalid incoming data or a failed probe stops the connection rather than silently escalating. **Poll (RCU OFF)** or **Stream (RCU ON)** can be selected explicitly while disconnected.
4. Poll mode retains the previously limited, fresh-status-checked legacy keys. Continuous stream mode is **monitoring only** and sends no front-panel keys. On disconnect, the application attempts RCU OFF only for a stream it explicitly started. A pre-existing stream is left alone. For an established session, a missing or rejected reply triggers at most one read-only status recovery on the same port. No control key is repeated. Stale telemetry is cleared while waiting; a second failure or serial I/O error requires manual reconnect.
5. If connection succeeds or fails, return to **App settings → Connection → Export RS-232 diagnostic report…**. Save the text file and review it before sharing. It contains the selected COM port, requested serial settings, timestamped TX/RX hex bytes, replies (including rejected frames, ACK/NAK, checksums, family, CAT reports and timeout results), and port-open errors. The report stays local until explicitly shared. The bounded log preserves the first 40 records and the most recent 900; export before starting another legacy session.

For legacy connection testing, please supply the amplifier hardware series and installed firmware version alongside the report. No firmware update is needed.

- **Original Expert 1K-FA:** explicitly select Original 1K-FA RS-232, 9600 baud 8N1. Both documented 35-byte binary status revisions are implemented. Power the amp on manually and use a data-only RS-232 cable with DTR (pin 4) disconnected. Confirm the correct cable against the SPE manuals. Opening a serial adapter can momentarily assert DTR; AmpSuite does not provide remote power-on.
- **Original 1K-FA experimental controls:** monitoring, input, antenna, band, power-level, display and Standby / Operate keys. Commands require fresh validated RX/home status. No automatic tuner, manual L/C, remote OFF, backlight, LCD mirror or menu controls on the legacy protocol until equivalent model-specific checks are verified on hardware. SWR is available in Standby TX only; in Operate the corresponding protocol word is gain, not ATU SWR. Standby power is exciter drive. Legacy temperature is normalized to Celsius.
- **1.3K-FA, 1.5K-FA and 2K-FA:** unchanged modern USB / RS-232 or compatible LAN-UNIT operation.
- **1.5K-Taurus:** new 15T status ID, compatible modern protocol; physical test still required.
- **1.0K-Taurus:** experimental recognition of candidate 10T / 10K IDs in an otherwise checksum-valid modern status frame. Monitoring only until a real status capture establishes the model and layout. These candidate IDs are not yet manufacturer-confirmed.
- No vendor executables or captured hardware frames are distributed.

References: [SPE original first-series protocol](https://www.spetlc.com/images/download/1K-FA/Expert-Protocol-EN.pdf), [SPE original later-series protocol](https://www.spetlc.com/images/download/1K-FA/EXPERT_Protocol_2.pdf), [SPE modern programmer guide](https://www.spetlc.com/images/download/SPE_Application_Programmers_Guide.pdf), [documented Taurus ID clarification](https://g0rvm.uk/spe-expert-amplifiers-programmers-guide/).

All new coverage is synthetic; no live hardware was connected. Use the original physical controls for unverified functions. Keep the radio in receive during connection and control testing.

---

## Remote power

A powered-down amplifier cannot supply normal telemetry. Remote ON is a different, model- and connection-specific function; no universal wake signal is sent by v5.0.6. See [remote power investigation](docs/REMOTE_POWER.md).

## Existing dashboard features

Windows x64 · Craig Magee, M9XDT

RF Output spans two columns in all three meter layouts. The upper-right window has antenna SWR above ATU SWR, each a compact horizontal bar and numeric reading. PA voltage, PA current and temperature share the lower row. Both SWR readings are sourced independently from reported telemetry; original 1K-FA does not report antenna-side SWR.

Select **RAG fade** in the Meter layout menu for a continuous green-to-amber-to-red RF power bar and large readouts. The colours indicate relative display scale only, not safe power limits.

To see the layout without a connection, open **App settings → Front panel**, turn on **Preview meters** and press **Done**.

Use the dashboard to send the front-panel TUNE key, open the amplifier’s CAT and antenna menus, and watch the power meter change scale with the 2K-FA. All three meter layouts have adjustable motion and return speed after TX.

The portable executable is unsigned and includes Python, Tk, Pillow and pySerial. No amplifier firmware update is needed.

## Set up CAT or antenna assignments on a 2K-FA

1. Close SPE Term and older AmpSuite windows. Extract the ZIP to a new folder and run **M9XDT-AmpSuite-v5.0.6.exe**. Click the intro to skip it.
2. Leave the radio in receive and the amp in standby. Choose **App settings → Connection → USB / serial**, select the amp’s COM port, press **Done** and **Connect**. F10 also opens the app navigation.
3. Check that **2K-FA**, **Standby**, **RX** and the intended **INPUT** agree with the amplifier. Check the warning and alarm fields. A reported alarm does not block ordinary menu navigation. TUNE and entering Operate remain separate checked actions.
4. Open **Amp menu**. This reads the display without sending a setup key. Compare the screen with your amplifier before making a change. If it is missing or differs, the normal SET/navigation keys remain available in RX, including during alarms. The LCD read retries automatically. Watch the physical display before making settings changes; tick **I’m watching the amp’s own LCD** to stop menu mirror requests.
5. Press **SET** once to enter setup. Use **Prev** and **Next** to highlight **CAT** or **ANTENNA**, then press **SET** to open the selected item. The separate **CAT info** key shows the current CAT information. The main dashboard’s **Antenna** key cycles the assigned antennas.
6. Follow the amplifier’s prompts for that input. Use **SET** to confirm and choose **SAVE** or **EXIT** as shown. Verify the result on the front panel. Some settings change immediately. Closing the window sends no key and does not save, exit or undo amplifier changes.

The amplifier controls its own menu order. A key acknowledgement only confirms receipt. If the connection drops during a change, check the physical display before pressing another key. **Read LCD** requests a fresh screen. The experimental LCD mirror shows text and selection highlights. Custom artwork and some symbols may be missing.

## Front-panel TUNE on the 2K-FA

1. Keep the radio in receive. Check the input, band and TX antenna. Exit SET or Manual Tune **on the amplifier** so its main screen is visible. The LCD viewer can stay open.
2. Select Standby, then click **TUNE** on the dashboard or in the viewer. One click sends one documented SPE TUNE key, with no confirmation dialog and no automatic mode change or PTT. The amplifier decides how to respond.
3. Warning codes, including antenna SWR, do not prevent TUNE. A reported alarm, TX, bypassed ATU or missing antenna still prevents automatic matching. Check the correct antenna selection and never use the internal tuner with another tuner. On a tunable antenna, follow the amplifier's own front-panel procedure.
4. AmpSuite mirrors the TUNE flag from checksum-valid LCD replies, including physical key presses. **TUNE acknowledged** confirms receipt only. **TUNE light ON/OFF** reports the actual indicator. A missing or unlit lamp does not manufacture a warning or imply success. All amplifier-reported warnings and alarms remain visible. Follow [SPE’s procedure in section 11.1(d)](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.3.0.pdf#page=30).

**Bypass** is a separate action inside SET → ANTENNA. It toggles the b marker for the highlighted entry. Leave the internal ATU bypassed when using an external tuner. Follow the amplifier’s prompts to save and exit. Never press the front-panel TUNE command on a setup page.

## Amplifier LCD backlight

With the amplifier connected and the radio in receive, open **App settings → Front panel**. Select **Light on** or **Light off**. These buttons work independently of the Amp menu window. Each press sends a single backlight command.

**Acknowledged** means the amplifier received the request. Its status report does not include brightness, so check the physical screen. If the reply is missing or mismatched, **unconfirmed** appears. AmpSuite keeps monitoring only if it can read valid status again.

If the 2K-FA screen is still dark, select **Amp menu…** beside the buttons. In Standby and RX, use **SET**, then **Prev** or **Next** to select **DISPLAY** and press **SET**. Check the backlight and contrast as described in [SPE’s 2K-FA manual, page 28](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.3.0.pdf#page=28). The shortcut opens the viewer and leaves the settings unchanged.

## 2K-FA power meter

| Level | Scale marks in watts |
| --- | --- |
| LOW | 0 · 150 · 300 · 450 · 600 |
| MID | 0 · 300 · 600 · 900 · 1,200 |
| MAX | 0 · 600 · 1,200 · 1,800 · 2,400 |

The amplifier’s status selects the scale in both layouts and in Instant, AVG and sample peak modes. A level change clears the previous RF average and peak. These display ranges do not change the amplifier output. Other amplifier models keep their existing scales.

## Smoother meters

Select **App settings → Front panel → Meter motion**. The default targets 60 FPS. Choose 30 FPS for lighter rendering or Instant to remove interpolation. **Preview meters** animates simulated readings while disconnected. No controls are enabled by the preview.

**App settings → Front panel → Return after TX** defaults to Gentle (1.2 s). Choose Quick (0.6 s), Slow (2 s) or Instant. Instant meter motion disables this effect. On return to RX the needles and bars settle while the numbers and mode update immediately. Missing SWR and PA readings show a dash. Temperature stays live. A new transmission, an alarm or a lost connection cancels the return.

Only the visual meter positions are smoothed. The numbers and operating state update with the latest received sample or the selected RF statistic. The amplifier is polled at about five status requests per second when the link is responsive. Actual timing depends on the PC, the link and the amplifier. The LCD is requested periodically to track the TUNE indicator and more frequently while the menu is open; unsuccessful reads are retried with backoff. The display scale for temperature should match the amplifier’s setting.

The complete M9XDT intro plays in eight seconds on startup. Esc, Enter or Space skips it. **About → Replay M9XDT intro** plays it again. The command-line option `--no-intro` opens the dashboard directly.

## Check a package

1. Press **F10 → Firmware → Open firmware**. Select an original PK1–PK5 or a ZIP. The collection picker includes PKs inside one further level of ZIPs. Extract RARs separately. Keep a backup of the original.
2. Check the package, model, hardware series and revision yourself. **KNOWN** means the package matches a normalised reference profile. **AUTO** means the program located a recognised layout without a full reference match. The June 2026 PK2 and PK3 contents are byte-identical. Filenames alone cannot identify the amplifier.
3. The header shows the CAT and operating table offsets within their respective banks. Enter whole kHz in **Table lookup** to see the CAT ID, operating band, tuner slot and filter ID. This uses the last validated values. It cannot measure physical relays, tuning memories or transmission permission. Multiple matches remain visible.
4. Press **Apply continuous HF preset** for the standard preset or enter your own edges and validate them. The separate 11 m split preset has been removed. Only the loaded copy changes; previously saved packages are not rewritten.
5. Check the displayed edges. Use **Export diagnostics** to record the last validated table set as JSON. The firmware editor retains its table lookup and diagnostic JSON export.
6. **Save as new package** requires a new filename with the same extension. The app verifies the encoded rows, package checksums and unchanged bytes, then reopens the result. It will not replace an existing file.

### Filter map preview

Open **F10 → Firmware → Filter map** with no file loaded to explore the seven 2K-FA output paths. Enter whole kHz or double-click a row. For example, 27555 selects schematic ID 1, relays K3 and K4. The upper path owns each shared crossover. The chart includes 30000 and 54000 kHz. These limits describe the drawing only.

Open a supported file for a comparison with the last validated values. The band grid shows the stored IDs. **Operating rows** lists individual ATU slots. For the two recognised PK1 layouts, **Check ranges** distinguishes different IDs from frequencies outside the drawing. Only different IDs contribute to the highlighted kHz count. A missing operating row leaves the reference visible without claiming that a relay is selected. **Board wiring** connects each 2K-FA channel to its J1 pin, driver, relay pair and inductors. The association of PK1 ID to channel is inferred from the operating bands. K15 selects the common output. With no file open, **Version index** lists the known layouts. The original 1K-FA Series II [tuner drawing](https://ok1hra.nagano.cz/Expert_Schematic_diagramsII.pdf#page=24) shows a variable LC network. It is separate from the Taurus.

PK2–PK5 retain their own stored IDs. **Selector map** appears when a single aligned 16-bit table is present in bank 2. AmpSuite marks a pattern-only match as a candidate. The firmware trace label requires the same normalised payload and table offset as a checked build. On the traced builds, the low byte of row field +4 reaches runtime field +16 or +18 and indexes a 16-bit output word. The displayed word is the final requested value, excluding switching transitions. The 60 m word 0x8080 shares the 40 m bit 0x0080 and adds bit 15. The extra 65–74.999 MHz row shares 0x0001 with 6 m in the checked examples. A [2015 interview, p. 48](https://www.ariroma.it/wp/wp-content/uploads/2015/09/URE-2015_08SPE-Totale.pdf#page=8) describes the early 1.3K-FA sharing its 50 MHz filter at 70 MHz. The table alone cannot establish later hardware revisions, passbands, contacts or enabled frequencies. The June 2026 PK2 and PK3 catalogue entries have identical file hashes. Confirm the actual model separately.

The **Response curve** shows ideal insertion attenuation clipped at 80 dB. The H2–H5 figures are extra attenuation relative to the carrier, modelled with ideal components and 50 Ω ports. The stored filter takes precedence where it differs from the drawing. These estimates cannot establish emissions, safe power or actual relay behaviour. Confirm the board revision independently. The [SPE 2K-FA schematic](https://www.cqham.ru/forum/attachment.php?attachmentid=240539&d=1471251454#page=29) shows the control and network on PDF pages 29–30.

**Export diagnostics** includes the static comparison and the current valid frequency lookup. The viewer closes when the validated image changes. The map is read-only and has no effect on firmware bytes, preset logic or live commands.

### Standard preset

The standard preset keeps matching CAT and operating boundaries. There is no longer a separate 11 m split preset in the editor. Previously saved packages can still be inspected normally.

When new edges no longer fit the original slot widths, the standard editor redistributes the affected band's frequency intervals across its existing slots. The slot and filter identifiers stay unchanged. The 2011 PK1 lacks a 60 m entry. That row is disabled. Three specific early experimental copies share 26.000 MHz between two bands. For these, the editor offers an optional in-memory repair moving the two 10 m lower edges to 26.001 MHz. Declining keeps them read-only.

## What is covered

The editor checks PK framing, block markers, sums, a single supported CAT and operating table, every row header, the table ending and the frequency ranges. It checks that a rebuild without edits produces identical bytes. It can recognise compatible revisions at changed offsets or package sizes. Unknown layouts and ambiguous candidates remain read-only. Only frequency and hold fields plus the additive package sums are writable. The program does not edit power, mode or fan settings or establish whether separate transmit conditions will permit operation.

AmpSuite supports live monitoring and controls separately from offline package editing. It does not read back or flash the amplifier's firmware. Use the manufacturer’s procedures for model-specific update support. Never infer amplifier acceptance or suitability from a successful file check.

## Live amplifier

Press F10 or move the pointer to the top edge for the menu. Use F11 for full screen. Under **Settings → Connection**, explicitly select the USB COM port or enter a compatible SPE LAN-UNIT address. Close Settings and press **Connect**. Use one control client at a time. The connection is optional for file editing.

**Settings → Front panel** includes the offline meter preview, analogue, segmented and RAG fade views, meter colours and background. Preview readings do not enable controls. The former live-monitor ATU / filter segments tab (including its local rigctld follow and CSV export) is removed. The firmware editor retains manual table lookup. Slot and filter IDs belong to the user-selected file. They do not confirm that the connected amp is running it. The 1.3K-FA V1 USB connection fix was confirmed working by a user on 21 December 2026. A 2K-FA operator confirmed live display in v4.8.1 and the front-panel TUNE fix during v4.8.2 testing. Verify menu selections and saved settings on the physical display. Both the standard 75-byte format and the 76-byte variants for the 1.3K-FA and 2K-FA retain checksum validation.

[Predistortion notes](docs/PREDISTORTION.md) · [Support Craig via PayPal](https://paypal.me/CraigM9XDT)

## Build from source

Use 64-bit Python 3.12 with Tk on Windows. Run **Build_Editor_Windows.cmd** from the extracted source folder to install the build dependencies and create a single executable in **dist**. With Pillow and pySerial installed, you can also run `py -3.12 spe_firmware_editor.py` directly. Run `py -3.12 -m unittest discover -v` on a desktop. Tests needing private firmware skip when no fixture directory is provided. See the verification report for the optional environment variables.

## Experimental use

Use at your own risk. The editor is provided without warranty. To the extent permitted by law, the creator accepts no liability for loss or damage arising from its use. Nothing in this notice excludes liability that cannot lawfully be excluded.

Copyright © 2026 Craig Magee (M9XDT). All rights reserved in the original M9XDT application and branding. This is an independent project. SPE firmware, software and marks belong to their respective owners. See [LICENSE](LICENSE).

