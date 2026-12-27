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

