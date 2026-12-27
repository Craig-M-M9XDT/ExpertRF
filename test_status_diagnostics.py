"""Read-only evidence from real status parsing and a simulated transport."""
import queue
import threading
import time
import unittest
from unittest.mock import patch

from amp_connection import REQUEST, Endpoint, parse_status, perform_control, read_status
from status_diagnostics import WARNING_CODES, ALARM_CODES, StatusHistory, meanings
from live_amp import poll
from test_amp_connection import fake_port
from test_front_panel import SimulatedAmp
from test_live_amp import EXAMPLE, frame


class DiagnosticsTests(unittest.TestCase):
    def test_warning_alarm_tables_distinct_and_unknown_not_clear(self):
        self.assertEqual(set(WARNING_CODES), set("NMASBPOYWKRTC"))
        self.assertEqual(set(ALARM_CODES), set("NSADHC"))
        for w in WARNING_CODES:
            status = parse_status(frame(EXAMPLE.replace(b"N,N", (w+",N").encode())))
            self.assertEqual(meanings(status), (w, WARNING_CODES[w], "N", "No alarms"))
        for a in ALARM_CODES:
            status = parse_status(frame(EXAMPLE.replace(b"N,N", ("N,"+a).encode())))
            self.assertEqual(meanings(status), ("N", "No warnings", a, ALARM_CODES[a]))
        self.assertEqual(meanings(parse_status(frame(EXAMPLE.replace(b"N,N", b"?,Z")))),
                         ("?", "Unknown warning code", "Z", "Unknown alarm code"))

    def test_exact_status_wire_bytes_and_descriptions_75_and_76(self):
        for code, suffix in ((b"13K", b"\r\n"), (b"13K", b",\r\n"),
                             (b"20K", b"\r\n"), (b"20K", b",\r\n"),
                             (b"15K", b"\r\n")):
            payload = EXAMPLE.replace(b"20K", code).replace(b"N,N", b"S,N")
            reply = frame(payload)[:-2]+suffix
            history = StatusHistory("SIMULATED")
            port = fake_port(reply[:12], reply[12:])
            self.assertEqual(read_status(port, history)[-1], "S / N")
            port.write.assert_called_once_with(REQUEST)
            sample = history.latest()
            self.assertEqual(sample.frame, reply)
            self.assertEqual(sample.frame[67], 0x53)
            self.assertEqual(sample.frame[69], 0x4e)
            self.assertEqual(sample.checksum[0], sample.checksum[1])
            self.assertIn("Warning: S (0x53, byte offset 67) — Antenna SWR warning", sample.details())
            self.assertIn("Alarm:   N (0x4E, byte offset 69) — No alarms", sample.details())
            self.assertIn("Raw HEX: "+reply.hex(" ").upper(), sample.details())

    def test_atu_and_antenna_swr_independent_raw_fields(self):
        payload = EXAMPLE.replace(b"S,R", b"O,T").replace(b" 0.00, 0.00", b" 1.23, 3.45")
        raw = frame(payload)
        self.assertEqual(raw[33:38], b" 1.23")
        self.assertEqual(raw[39:44], b" 3.45")
        status = parse_status(raw)
        self.assertEqual(status[10:12], ("1.23", "3.45"))
        history = StatusHistory("SIMULATED")
        history.record(raw, status)
        details = history.latest().details()
        self.assertIn("ATU SWR: 1.23 — raw ASCII ' 1.23', bytes 33–37", details)
        self.assertIn("Antenna SWR: 3.45 — raw ASCII ' 3.45', bytes 39–43", details)
        self.assertNotIn("RX: SWR", details)
        rx = frame(EXAMPLE)
        history.record(rx, parse_status(rx))
        self.assertIn("RX: SWR fields are reported values, not live RF measurements.", history.latest().details())

    def test_bad_checksum_is_captured_but_not_trusted(self):
        reply = bytearray(frame(EXAMPLE.replace(b"N,N", b"S,N")))
        reply[67] = ord("N")  # Do not adjust checksum.
        history = StatusHistory("SIMULATED")
        port = fake_port(bytes(reply))
        with self.assertRaisesRegex(ValueError, "checksum"):
            read_status(port, history)
        self.assertEqual(history.latest().frame, bytes(reply))
        self.assertIsNone(history.latest().status)
        self.assertIn("MISMATCH", history.latest().details())
        self.assertIn("not trusted", history.latest().details())
        self.assertNotIn("Warning: N", history.latest().details())
        port.write.assert_called_once_with(REQUEST)

    def test_partial_timeout_captured_without_decoding(self):
        history = StatusHistory("SIMULATED")
        port = fake_port(frame(EXAMPLE)[:30], b"")
        with patch("amp_connection.time.monotonic", side_effect=[0, .1, .2, 1., 1.]):
            with self.assertRaisesRegex(ValueError, "No valid complete status"):
                read_status(port, history)
        self.assertEqual(history.latest().frame, frame(EXAMPLE)[:30])
        self.assertIsNone(history.latest().status)
        self.assertIsNone(history.latest().checksum)
        self.assertIn("REJECTED", history.latest().details())

    def test_command_status_reads_logged_without_extra_requests(self):
        before = frame(EXAMPLE.replace(b"N,N", b"S,N"))
        after = frame(EXAMPLE)
        history = StatusHistory("SIMULATED")
        port = fake_port(before, bytes.fromhex("AA AA AA 01 11 11"), after)
        value, _ = perform_control(port, "set", threading.Event(), time.monotonic()+2, status_trace=history)
        self.assertEqual(value[-1], "N / N")
        self.assertEqual([s.status[-1] for s in history.snapshot()[0]], ["S / N", "N / N"])
        self.assertEqual([c.args[0] for c in port.write.call_args_list],
                         [REQUEST, bytes.fromhex("55 55 55 01 11 11"), REQUEST])

    def test_ring_buffer_and_report_preserve_recent_codes(self):
        history = StatusHistory("USB / serial COM5", limit=2)
        for code in (b"A,N", b"S,N", b"N,N"):
            raw = frame(EXAMPLE.replace(b"N,N", code))
            history.record(raw, parse_status(raw))
        samples, n = history.snapshot()
        self.assertEqual(n, 3)
        self.assertEqual([s.number for s in samples], [2,3])
        report = history.report()
        self.assertIn("Retained 2 of 3", report)
        self.assertIn("Antenna SWR warning", report)
        self.assertIn("No warnings", report)
        self.assertIn("No alarms", report)
        self.assertNotIn("No selected antenna", report)

    def test_worker_records_fresh_warning_transition_no_key(self):
        amp = SimulatedAmp()
        amp.data = EXAMPLE.replace(b"N,N", b"S,N")
        stop, events, commands, lights = threading.Event(), queue.Queue(), queue.Queue(), queue.Queue()
        history = StatusHistory("SIMULATED")
        worker = threading.Thread(target=poll, args=(stop, events, Endpoint("USB", "SIMULATED"),
                                                    commands, lights, history), daemon=True)
        with patch("live_amp.open_endpoint", return_value=amp):
            worker.start()
            try:
                self.assertEqual(events.get(timeout=3)[1][-1], "S / N")
                self.assertEqual(history.latest().status[-1], "S / N")
                amp.data = EXAMPLE
                while True:
                    data = events.get(timeout=3)[1]
                    if data and data[-1]=="N / N":
                        break
                self.assertEqual(history.latest().status[-1], "N / N")
                self.assertEqual(amp.keys, [])
                self.assertIn("Antenna SWR warning", history.report())
            finally:
                stop.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())

    def test_legacy_flag_word_meanings_not_modern_code_table(self):
        self.assertEqual(meanings(("1K-FA", "BAND / ALARM")),
                         ("BAND", "Out of band", "ALARM", "Alarm flag set"))
