# Remote power-on investigation (Alpha 3)

## Current behaviour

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

## Acceptance criteria for a future experimental USB ON control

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

No wake pulse has been added in Alpha 3. The new bounded legacy reply-recovery
path never toggles DTR/RTS or wakes an amplifier.
