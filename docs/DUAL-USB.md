# AmpSuite dual-amplifier development preview

This branch ports the original v4.8-co1-2 development work to the v5.1.1
baseline (3c0f30c2fac3b52d17f3b938e42ee5f2774da0de). It is not a release.
The existing single-amplifier page, firmware editor, USB wake support,
legacy RS-232 handling and 75/76-byte parser remain available.

## Scope

- Two separate direct amplifier USB serial connections, 115200 8N1.
- A and B have independent workers, port identities, status and diagnostics.
- Independent control is the default. A deliberate selection of paired
  mode enables the original stricter preflight and both-amplifier controls.
- 1.3K-FA, 1.5K-FA and 2K-FA: development controls with fresh RX checks.
  Taurus and ambiguous 10K identities are monitor-only in dual mode.
  The original 1K-FA legacy serial protocol remains single-amplifier only.
- Use matching USB serial IDs to restore assignments; no automatic opening.
- No automatic PTT, tune, alarm-clear, firmware writes or wake pulses.
  The single-amplifier wake path is unchanged; independent dual wake is
  a subsequent stage.
- Two modern USB links use the current adaptive 200 ms / 125 ms status
  cadence, independently. Display updates are limited to changed state.
- Each card's Status log exports that session's received packets, checksums,
  SWR fields and timing. No data is sent by exporting a diagnostic log.
- The 2K-FA card shows the additional reported lower-heatsink, internal
  combiner temperature and RX antenna; the original public status tuple
  and diagnostics remain 16 fields.
- The optional CO1-2 page is a **receive-only external isolated interface**
  monitor. It is not a decoded native CO1-2 protocol.

## Offline simulation first

Open F10 → Dual USB. Use the 1.3K demo or 2K-FA demo or launch
`python spe_firmware_editor.py --no-intro --dual-demo 20K`.
The 2K simulator begins with no selected ports. Choose virtual COM5 and
COM7 and press Connect both. Verify Display on A advances only A's counter.
Try Independent, changing B's level or antenna, then choose CO1-2 paired.
Mismatches, stale status, warnings, alarms and TX prevent paired Operate.
The simulated TX sample shows arithmetic A+B and A/B difference only
when both report TX close together. These are not measured combiner output.
Exit demo returns to disconnected physical sessions.

## Physical preview validation

Do not use this development build to control a transmitting station until
the two individual amplifier links have been verified in receive. Disable
RF drive/PTT; close other control software. Disconnect Live amplifier.
Identify each amplifier's own direct USB serial port separately using the
OS's device list. Scan ports, select A, connect and verify the model and
Display key at the physical amplifier. Then connect B and verify separately.
Export separate status logs. Check that removing B does not disconnect A
and that duplicate assignments are rejected.

Paired mode is not the same as hardware synchronisation. The software
cannot confirm the physical combiner, identical firmware/menu setup, CAT,
ALC, antenna routing or protection wiring. Two separate USB writes are not
atomic; an ACK failure or interrupted action requires inspection of both
physical units before continuing. Neither a pair sum nor a software check
establishes the actual CO1-2 output or safe operation.

The third serial interface is optional and must be electrically compatible
and isolated. Never connect a PC RS-232 cable to the SPE CO1-2 REMOTE
socket. Opening even a receive-only port may change modem control lines.
The optional AmpSuite contacts v1 format is an external bridge format,
not SPE's native protocol. Missing/malformed bridge heartbeats inhibit
paired changes when monitoring is enabled.

## Verification and next stages

The recovered 2K test matrix includes 1,188 valid settings, 5,940 mismatches,
231 warning/alarm cases and 121 TX pairs. Additional tests cover v5.1.1
75/76-byte decoding, duplicate USB device identity, session separation,
stale state, cancellation, lost acknowledgments and single-mode wake exclusion.
CI tests native Windows, macOS and Linux desktop startup. The Windows
artifact is a development test package, not a published version.
Physical dual amplifier and CO1-2 validation is still outstanding.
Next: independent USB wake bound to each verified identity, per-amplifier
native meter layouts and settings, then legacy/LAN dual transport evaluation.
