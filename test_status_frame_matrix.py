"""Read-only status frame regression matrix; synthetic except CAPTURE."""
import unittest
from unittest.mock import Mock
from amp_connection import MODELS, REQUEST, parse_status, read_status

CAPTURE = bytes.fromhex("AA AA AA 43 2C 31 35 4B 2C 53 2C 52 2C 41 2C 31 2C 30 39 2C 31 62 2C 30 72 2C 4C 2C 30 30 30 30 2C 20 30 2E 30 30 2C 20 30 2E 30 30 2C 20 30 2E 30 2C 20 30 2E 30 2C 20 33 33 2C 30 30 30 2C 30 30 30 2C 4E 2C 4E 2C 3C 0D 2C 0D 0A")

def fixture(model, extended):
    payload = CAPTURE[4:71].replace(b"15K", model)
    return CAPTURE[:4] + payload + sum(payload).to_bytes(2, "little") + (b",\r\n" if extended else b"\r\n")

class StatusMatrix(unittest.TestCase):
    def test_real_capture(self):
        status = parse_status(CAPTURE)
        self.assertEqual(status[:3], ("1.5K-FA", "Standby", "RX"))
        self.assertEqual(status[-1], "N / N")

    def test_all_modern_ids(self):
        for model, name in MODELS.items():
            for extended in (False, True):
                with self.subTest(model=model, extended=extended):
                    packet = fixture(model.encode(), extended)
                    if extended and model not in ("13K", "15K", "20K"):
                        # No physical capture yet: preserve current restriction.
                        with self.assertRaises(ValueError):
                            parse_status(packet)
                        continue
                    self.assertEqual(parse_status(packet)[0], name)
                    port = Mock()
                    port.write.side_effect = len
                    port.read.side_effect = [packet[:20], packet[20:75]] + ([packet[75:]] if extended else [])
                    self.assertEqual(read_status(port), parse_status(packet))
                    port.write.assert_called_once_with(REQUEST)
                    bad = bytearray(packet)
                    bad[71] ^= 1
                    with self.assertRaises(ValueError):
                        parse_status(bytes(bad))
                    with self.assertRaises(ValueError):
                        parse_status(packet[:-1])

    def test_unknown_model(self):
        for extended in (False, True):
            with self.assertRaises(ValueError):
                parse_status(fixture(b"ZZZ", extended))

if __name__ == "__main__":
    unittest.main()
