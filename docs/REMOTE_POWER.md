# Remote power-on investigation (v5.0.8)

## Validated 2K-FA direct USB wake

On 29 December 2026 Craig Magee (M9XDT) confirmed a physical OFF-to-ON
transition on his 2K-FA (COM19, 115200 baud, firmware 08-06-26-A) using
the independent M9XDT USB Wake Test v1.0. The subsequent read-only status
poll returned a 76-byte checksum-valid 20K / Standby / RX frame.
The verified sequence requested DTR=1, DTR=0, RTS=1, held for one second,
then DTR=1, RTS=0 and closed the wake handle. Verification reopened with
DTR/RTS requested deasserted. Valid status arrived 1.68 seconds after
the first pulse transition. Credit: Ronald Panetta (WB2WGH) originated the earlier Node-RED Python
wake script; Adrian Fewster relayed it. Ian Ferrell's newer
[Expert Amp Server](https://github.com/FtlC-ian/expert-amp-server) and
Node-RED integration demonstrate direct DTR/RTS signalling without that
Python script, as well as the amplifier-style LCD mirror.

v5.0.8 integrates the same sequence into one exclusive worker, supports
only a previously identified direct USB 2K-FA on the unchanged selected
port in the current session, requires operator confirmation, requests
idle-low on normal opens, and never automatically re-pulses. It verifies
a checksum-valid 2K-FA status before handing the same verification
handle to normal monitoring. The standalone physical result is not a
physical test of the integrated app. Other models/transports remain disabled.
No official-terminal modem-line capture was made; this is verified by
the successful community sequence and physical feedback instead.

## v5.0.8 cross-model USB patch

Ronald Panetta reports the same Python pulse for the 1.3K-FA, 1.5K-FA
and 2K-FA: https://speexpertamps.groups.io/g/main/topic/amp_turn_on_via_api_serial/118749833.
SPE documents USB on/off for the Taurus series:
https://www.spetlc.com/images/download/1.5K-FA_Taurus/User.Manual.EXPERT.1.5K-TAURUS.EN-rev.1.1.pdf
and https://www.spetlc.com/en/faq-10taurus-uk.html.
The cross-model patch binds the pulse to the latest known model (13K,
15K, 20K, 15T, or confirmed 10T), requires fresh matching status on
handoff, and continues to reject unknown/ambiguous 10K and legacy/LAN
transport. Taurus exact pulse remains experimental. No new firmware or
power-off support is introduced.

## Previous behaviour

The existing software sends the documented OFF key, then ends its serial worker.
This is expected: the amplifier's running processor may no longer supply status.
There is no ON command in the current command table. Normal connection opens the
serial port with DTR and RTS requested low; do not change that default.

## Documented paths

- [Original 1K-FA protocol, revision 2](https://www.spetlc.com/images/download/1K-FA/EXPERT_Protocol_2.pdf#page=4):
  RS-232 DTR controls power on this model. The existing data-only cable profile
  deliberately isolates DTR. A separate, explicitly selected power-control
  profile would require the manufacturer's specified wiring. A sustained high
  state may prevent the front-panel OFF key working.
- [1.3K-FA third-series manual, page 82](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.3.0.Third.Series.pdf#page=82)
  and [1.5K-FA third-series manual, page 82](https://www.spetlc.com/images/download/1.5K-FA/User.Manual.EXPERT.1.5K-FA-EN-rev.3.2.Third.Series.pdf#page=82):
  SPE Term has ON and OFF in the USB and newer RS-232 variants. For the newer
  RS-232 PORT, SPE documents a separate CAT REMOTE ON cable circuit; DTR on the
  PC must not be assumed to map to the original 1K-FA's wiring. SPE warns about
  uncontrolled transitions when a PC reboots or an adapter is inserted.
- [2K-FA manual, CAT connector](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.3.0.pdf#page=33):
  independent CAT REMOTE ON input. The older 2K-FA RS-232 terminal instructions
  disabled software ON/OFF in a transceiver-controlled remote installation.
- [SPE Expert user group reports](https://speexpertamps.groups.io/g/main/topic/powering_on_an_spe_via_the/90442363):
  USB power-on appears to use modem-control line signalling, not a UART byte
  command. Reports are hardware-specific; the exact waveform must be captured
  or verified on the chosen model rather than blindly copied to every device.

## Original investigation criteria (including other models)

1. Identify exact amplifier, hardware revision, physical USB interface and
   firmware; verify the COM port remains enumerated after front-panel OFF.
2. Capture the official terminal's DTR/RTS transitions in a read-only trace
   while the radio cannot transmit, with the amp's rear mains switch enabled.
3. Implement explicit operator-confirmed ON, never automatic ON on app launch,
   reconnection, port discovery, timeout or a failed command.
4. Use one worker/port owner; separate wake signalling from normal polling.
   Verify fresh valid model-specific status after startup; disable all control
   keys until it arrives. Do not claim a power-on success without status or
   verified physical feedback.
5. Test with the intended amplifier while RF drive and PTT are disabled; verify
   normal connect/disconnect, power-off, manual ON and manual OFF still work.
   No remote power support for an unspecified transport or unvalidated wiring.

The original v5.0 had no wake pulse. The bounded legacy reply-recovery
path still never toggles DTR/RTS or wakes an amplifier.
