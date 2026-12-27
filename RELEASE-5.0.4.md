# M9XDT AmpSuite v5.0.4 — OPERATE and raw status test

Windows x64 test prerelease based on v5.0.3. The stable v5.0 release and prior test builds remain available.

## What's changed

- In Standby/RX, the OPERATE button is now available when the amplifier reports S / N (antenna SWR warning / no alarm), as well as N / N.
- Existing explicit readiness confirmation remains. Verify the antenna, SWR and readiness before confirming. One documented front-panel mode key (0x0D) is sent; actual mode is read back, not inferred from acknowledgement.
- Fresh status and the confirmed amplifier/antenna selection are rechecked before dispatch. TX, actual alarms, unrelated warnings, unsupported states, and expired/cancelled requests still block the mode key. No PTT, alarm clear, automatic transition or bypass of amplifier protection.
- The v5.0.3 direct TUNE fix, power meter and stacked antenna/ATU SWR dashboard are unchanged.
- Raw status diagnostics remain intact: exact warning/alarm bytes, timestamps, checksums, raw HEX/ASCII, both independent SWR readings and export of the most recent 600 attempts. S / N is not rewritten to N / N.

## Suggested test

With the radio in receive, connect to the amplifier in Standby, verify the physical display and the intended antenna. If the reported status is S / N, compare the physical and AmpSuite OPERATE controls. Only proceed with normal operation after confirming antenna readiness; the amplifier retains its own protection and may decline the request. Confirm that the displayed mode follows the actual status. Verify the previously working TUNE control. Export Status diagnostics to compare the reported warning before and after each action. Do not provoke a fault or transmit solely to generate a diagnostic.

Automated checks use simulated amplifier replies; this prerelease still requires physical amplifier testing. No amplifier firmware is modified. Diagnostic reports stay local until deliberately shared.
