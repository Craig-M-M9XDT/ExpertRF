# M9XDT AmpSuite v5.0 — legacy connection recovery and RAG meter

Windows x64 release from main, incorporating the Alpha 3 improvements. Original 1K-FA connectivity remains experimental: the reported initial connection and subsequent drop during control use on 26 December still requires physical-hardware confirmation.

## Changes
- One bounded read-only recovery for a missing/rejected/malformed reply in an already established original 1K-FA session. No retry of control keys, no automatic COM-port reopening or mode switch.
- No additional startup probe if the initial connection is silent. Existing stream remains monitoring-only and is not stopped if the app did not initiate it.
- Fresh-status controls remain gated; stale telemetry is cleared after 1.5 seconds. The transaction watchdog allows up to 5.5 seconds to finish a bounded exchange and recovery, then disconnects if status is not restored.
- Uncertain commands are explicitly labelled unconfirmed even if status recovery succeeds. Exported serial logs name the control stage, recovery result and raw TX/RX.
- New selectable RAG fade RF meter, with green-to-amber-to-red relative to the current display range (not safety limits), plus larger numeric readouts. Existing meter styles retained.
- Startup splash/intro is now eight seconds, preserving the full animation and Skip option.
- Removed the separate 11 m split preset from the editor. Previously saved packages and historical compatibility checks are retained; no firmware is modified in place.
- Existing model support, command restrictions, DTR/RTS settings and modern USB/LAN protocol are unchanged.

## Bench validation
1. Before connecting, close SPE Console; disable RF drive, manually power the amplifier and leave it in Standby RX. Use the documented original 1K-FA data-only straight-through RS-232 cable with DTR pin 4 disconnected.
2. Confirm the exact model/hardware series and firmware, select the known COM port and Auto. Leave it idle for at least 2 minutes; export diagnostics.
3. If the connection is stable in Poll mode, try one permitted basic function at a time while remaining in RX. Compare the physical amplifier display with AmpSuite. Record the exact function and software message if anything fails. Stream mode is monitoring-only.
4. Export the RS-232 report before starting another session. No firmware update is necessary.

Original 1K-FA connectivity and firmware editing remain experimental. Automated tests use synthetic responders, not a physical amplifier. A protocol capture is still required to confirm that the hardware disconnects are resolved. Remote power-on is not implemented: the amplifier must be powered on manually. Existing v4.8.3 and diagnostic v4.8.5 releases remain available for fallback.


---

# M9XDT AmpSuite 4.8.3

22 December 2026 · Windows x64

**RF Output is now twice as wide** in both dashboard layouts. The analogue needle sweeps across the wider scale, and the linear power bar now has 60 segments.

## Dashboard changes

- **ATU SWR** stays at the top right and shows the match at the tuner input. Antenna SWR has been removed from the dashboard, status strip and colour picker.
- PA voltage, PA current and temperature share the lower row. Your meter colours and adjustable return speed after TX are preserved.
- The 2K-FA keeps its 600 W LOW, 1,200 W MID and 2,400 W MAX scales. Front-panel TUNE, CAT and antenna controls are unchanged.

## LCD backlight

**Light on** and **Light off** in **App settings → Front panel** now stay available in RX with Amp menu open. The response appears beside the buttons. A missing or mismatched reply shows as **unconfirmed**. AmpSuite keeps the connection if fresh status is valid and never repeats the command.

Check the physical LCD after an acknowledgement. The 2K-FA does not report brightness in its status message. If the screen stays dark, use the new **Amp menu…** shortcut and check **SET → DISPLAY** in Standby and RX.

## Get started

Close SPE Term and any previous AmpSuite window. Extract **M9XDT-AmpSuite-v4.8.3-Windows-x64.zip** to a new folder and run **M9XDT-AmpSuite-v4.8.3.exe**. This portable Windows build is unsigned and includes its own runtime. No amplifier firmware update is required.

Use **App settings → Front panel → Preview meters** while disconnected to try both layouts with simulated readings.

[User guide](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/blob/v4.8.3/README.md) · [Verification](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/blob/v4.8.3/docs/VERIFICATION.md) · [Support Craig via PayPal](https://paypal.me/CraigM9XDT)

73, Craig M9XDT
