"""Read-only status frame regression matrix; synthetic except CAPTURE."""
import unittest
from unittest.mock import Mock, patch
from amp_connection import (COMMANDS, MODELS, Endpoint, control_allowed,
                            open_endpoint, parse_status, read_status)
from legacy_protocol import LEGACY_MODES, LegacyPort, parse_legacy_status
from status_diagnostics import StatusHistory
from test_legacy_protocol import packet as legacy_packet

CAPTURE = bytes.fromhex("AA AA AA 43 2C 31 35 4B 2C 53 2C 52 2C 41 2C 31 2C 30 39 2C 31 62 2C 30 72 2C 4C 2C 30 30 30 30 2C 20 30 2E 30 30 2C 20 30 2E 30 30 2C 20 30 2E 30 2C 20 30 2E 30 2C 20 33 33 2C 30 30 30 2C 30 30 30 2C 4E 2C 4E 2C 3C 0D 2C 0D 0A")

# Keep expected identities independent of the implementation under test.
EXPECTED = {"13K": "1.3K-FA", "15K": "1.5K-FA", "20K": "2K-FA",
            "15T": "1.5K-Taurus", "10T": "1.0K-Taurus", "10K": "1.0K-Taurus?"}
EXTRA_COMMA = {"13K", "15K", "20K", "15T", "10T"}
REVISIONS = (0x80, 0xA0, 0xA1)
POLL = bytes.fromhex("55 55 55 01 90 90")
LEGACY_POLL = bytes.fromhex("55 55 55 01 81 81")


def fixture(model, extended, *edits):
    payload = CAPTURE[4:71].replace(b"15K", model.encode())
    for old, new in edits:
        assert old in payload and len(old) == len(new)
        payload = payload.replace(old, new, 1)
    checksum = sum(payload).to_bytes(2, "little")
    return CAPTURE[:4] + payload + checksum + (b",\r\n" if extended else b"\r\n")


def modern_formats():
    for model in EXPECTED:
        yield model, False
        if model in EXTRA_COMMA:
            yield model, True


def original(rev):
    return legacy_packet(revision=rev, flags=0 if rev == 0x80 else 0x80,
                         context=0, watts=0)


class Reply:
    """Return at most the requested byte count, respecting a chosen split."""
    def __init__(self, data, split):
        self.chunks = [data[:split], data[split:]]
        self.writes = []

    def reset_input_buffer(self):
        pass

    def write(self, data):
        self.writes.append(data)
        return len(data)

    @property
    def in_waiting(self):
        return len(self.chunks[0]) if self.chunks else 0

    def read(self, n):
        if not self.chunks or not 0 < n:
            raise AssertionError("Read past reply or invalid length")
        data = self.chunks.pop(0)
        if len(data) > n:
            self.chunks.insert(0, data[n:])
        return data[:n]


class StatusMatrix(unittest.TestCase):
    def test_real_capture_on_manually_selected_usb_port(self):
        serial = Mock()
        serial.Serial.return_value = Reply(CAPTURE, 72)  # CR in the checksum
        with patch.dict("sys.modules", {"serial": serial}):
            serial.Serial.return_value.open = Mock()
            port = open_endpoint(Endpoint("USB", "COM9"))
        self.assertEqual(port.port, "COM9")
        port.open.assert_called_once_with()
        trace = StatusHistory("USB / serial COM9")
        status = read_status(port, trace)
        self.assertEqual(status, ("1.5K-FA", "Standby", "RX", "09", "0", "L", "1", "1",
                                  "A", "Bypass", "0.00", "0.00", "0.0", "0.0", "33", "N / N"))
        self.assertEqual(port.writes, [POLL])
        self.assertEqual(trace.latest().frame, CAPTURE)
        self.assertEqual(trace.latest().checksum, (0x0D3C, 0x0D3C))
        self.assertIn("Parser: ACCEPTED", trace.latest().details())

    def test_taurus_comma_reply_keeps_diagnostics_and_control_limits(self):
        for model in ("15T", "10T"):
            with self.subTest(model=model):
                edits = ((b",1b,", b",1a,"), (b",N,N,", b",S,H,"))
                standard = fixture(model, False, *edits)
                packet = fixture(model, True, *edits)
                self.assertEqual(packet, standard[:-2] + b",\r\n")
                trace = StatusHistory("USB / serial /dev/cu.test")
                port = Reply(packet, 73)
                status = read_status(port, trace)
                self.assertEqual(status, parse_status(standard))
                self.assertEqual(status[0], EXPECTED[model])
                self.assertEqual(status[-1], "S / H")
                self.assertFalse(control_allowed("operate", status))
                self.assertFalse(control_allowed("clear_alarm_log", status))
                sample = trace.latest()
                self.assertEqual(sample.frame, packet)
                self.assertEqual(sample.checksum, (sum(packet[4:71]),) * 2)
                self.assertIn("Parser: ACCEPTED", sample.details())
                self.assertIn("Warning: S", sample.details())
                self.assertIn("Alarm:   H", sample.details())
                self.assertEqual(port.writes, [POLL])

    def test_damaged_taurus_reply_is_never_trusted(self):
        for model in ("15T", "10T"):
            for offset in (71, 72, 73, 74, 75):
                with self.subTest(model=model, offset=offset):
                    damaged = bytearray(fixture(model, True))
                    damaged[offset] ^= 1
                    port = Reply(bytes(damaged), 72)
                    trace = StatusHistory("Test")
                    with self.assertRaises(ValueError):
                        read_status(port, trace)
                    self.assertIsNone(trace.latest().status)
                    self.assertIn("not trusted", trace.latest().details())
                    self.assertEqual(port.writes, [POLL])

    def test_all_modern_ids_and_read_boundaries(self):
        self.assertEqual(MODELS, EXPECTED)
        for model, extended in modern_formats():
            packet = fixture(model, extended)
            expected = (EXPECTED[model],) + parse_status(CAPTURE)[1:]
            for split in range(1, len(packet)):
                with self.subTest(model=model, length=len(packet), split=split):
                    port = Reply(packet, split)
                    self.assertEqual(read_status(port), expected)
                    self.assertEqual(port.writes, [POLL])
                    self.assertFalse(port.chunks)

    def test_original_1k_binary_revisions_and_read_boundaries(self):
        for rev in REVISIONS:
            packet = original(rev)
            for split in range(1, len(packet)):
                with self.subTest(revision=rev, split=split):
                    raw = Reply(packet, split)
                    status = read_status(LegacyPort(raw, mode=LEGACY_MODES[1]))
                    self.assertEqual(status[:8], ("1K-FA", "Standby", "RX", "04", "0.0", "L", "1", "1"))
                    self.assertEqual(status[-2:], ("42", "N / N"))
                    self.assertEqual(raw.writes, [LEGACY_POLL])
                    self.assertFalse(raw.chunks)

    def test_no_unverified_extensions_or_unknown_ids(self):
        for model in [*EXPECTED, "ZZZ"]:
            for extended in (False, True):
                if model in EXPECTED and (not extended or model in EXTRA_COMMA):
                    continue
                with self.subTest(model=model, extended=extended):
                    packet = fixture(model, extended)
                    trace = StatusHistory("Test")
                    port = Reply(packet, 73)
                    with self.assertRaises(ValueError):
                        read_status(port, trace)
                    self.assertEqual(port.writes, [POLL])
                    sample = trace.latest()
                    self.assertEqual(sample.checksum[0], sample.checksum[1])
                    self.assertIsNone(sample.status)
                    self.assertIn("not trusted", sample.details())

    def test_each_truncation_and_single_bit_error(self):
        frames = [(parse_status, fixture(*args)) for args in modern_formats()]
        frames.extend((parse_legacy_status, original(rev)) for rev in REVISIONS)
        for decode, packet in frames:
            with self.subTest(header=packet[:8], length=len(packet)):
                for length in range(len(packet)):
                    with self.assertRaises(ValueError, msg=f"length={length}"):
                        decode(packet[:length])
                for bit in range(8 * len(packet)):
                    damaged = bytearray(packet)
                    damaged[bit // 8] ^= 1 << (bit % 8)
                    with self.assertRaises(ValueError, msg=f"bit={bit}"):
                        decode(bytes(damaged))

    def test_invalid_fields_with_recomputed_checksum(self):
        for model, extended in modern_formats():
            for edit in ((b",S,", b",X,"), (b",R,", b",?,"), (b",1,", b",3,"),
                         (b",09,", b",9X,"), (b",1b,", b",Xb,"), (b",L,", b",Q,"),
                         (b",N,N,", b", ,N,"), (b",N,N,", b",N, ,"), (b",S,", b";S,")):
                with self.subTest(model=model, extended=extended, edit=edit):
                    with self.assertRaises(ValueError):
                        parse_status(fixture(model, extended, edit))

    def test_tx_alarm_and_limited_id_controls(self):
        for model, extended in modern_formats():
            with self.subTest(model=model, extended=extended):
                tx = parse_status(fixture(model, extended, (b",S,R,", b",O,T,")))
                self.assertEqual(tx[1:3], ("Operate", "TX"))
                self.assertFalse(any(control_allowed(key, tx) for key in COMMANDS))
                danger = parse_status(fixture(model, extended, (b",1b,", b",1a,"),
                                              (b",N,N,", b",S,H,")))
                self.assertEqual(danger[-1], "S / H")
                for key in ("operate", "tune", "atu_bypass", "clear_alarm_log"):
                    self.assertFalse(control_allowed(key, danger))
                if model in ("10K", "10T"):
                    rx = parse_status(fixture(model, extended, (b",1b,", b",1a,")))
                    allowed = {key for key in COMMANDS if control_allowed(key, rx)}
                    self.assertEqual(allowed, set() if model == "10K" else
                                     {"cat", "left", "right", "set", "display", "clear_alarm_log"})


if __name__ == "__main__":
    unittest.main()
