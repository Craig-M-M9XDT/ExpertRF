"""Worker-level regressions for intermittent original 1K-FA replies."""
import queue
import threading
import time
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from amp_connection import Endpoint
from legacy_protocol import LEGACY_MODES, LEGACY_STATUS_REQUEST, LegacyPort, LegacyTrace, key_frame
from live_amp import Monitor, poll, LEGACY_RECOVERING
from test_legacy_protocol import SerialFake, packet


class LegacyRecoveryTests(unittest.TestCase):
    def run_worker(self, replies, action=None):
        stop = threading.Event()
        commands = queue.Queue()
        raw = SerialFake(replies)
        trace = LegacyTrace("COM1", LEGACY_MODES[1])
        endpoint = Endpoint("LEGACY", "COM1", LEGACY_MODES[1], trace)
        port = LegacyPort(raw, mode=LEGACY_MODES[1], trace=trace)
        results = []

        class Events:
            def put(self, event):
                results.append(event)
                if len(results) == 1 and event[1] is not None and action:
                    commands.put((action, time.monotonic()+2, None, event[1], False))
                elif len([e for e in results if e[1] is not None]) == 2:
                    stop.set()

        with patch("live_amp.open_endpoint", return_value=port), \
                patch.multiple("legacy_protocol", REPLY_TIMEOUT=.01, POLL_SPACING=0), \
                patch("live_amp.POLL_INTERVAL", .001):
            poll(stop, Events(), endpoint, commands, queue.SimpleQueue())
        return results, raw.out, trace.report()

    def test_idle_missed_reply_recovers_without_reopening(self):
        status = packet(flags=0x10, context=0)
        result, writes, report = self.run_worker([status, b"", status])
        self.assertEqual(len([e for e in result if e[1] is not None]), 2)
        self.assertEqual(writes, [LEGACY_STATUS_REQUEST]*3)
        self.assertIn("RECOVERY", report)

    def test_key_no_reply_refreshes_status_without_repeating_key(self):
        status = packet(flags=0x10, context=0)
        result, writes, report = self.run_worker([status, status, b"", status], "display")
        self.assertIsNotNone(result[-1][1])
        self.assertTrue(result[-1][3])
        self.assertIn("unconfirmed", result[-1][2].lower())
        self.assertEqual(writes, [LEGACY_STATUS_REQUEST, LEGACY_STATUS_REQUEST,
                                  key_frame("display"), LEGACY_STATUS_REQUEST])
        self.assertIn("RECOVERY", report)

    def test_ack_then_missing_status_never_replays_key(self):
        status = packet(flags=0x10, context=0)
        ack = bytes.fromhex("AA AA AA 01 06 06")
        result, writes, _ = self.run_worker([status, status, ack, b"", status], "display")
        self.assertIsNotNone(result[-1][1])
        self.assertIn("unconfirmed", result[-1][2].lower())
        self.assertEqual(writes, [LEGACY_STATUS_REQUEST]*2 + [key_frame("display")]
                         + [LEGACY_STATUS_REQUEST]*2)

    def test_preexisting_stream_recovers_without_sending_any_bytes(self):
        stop = threading.Event()
        status = packet(flags=0x10, context=0)
        raw = SerialFake([])
        raw.buf.extend(status)
        port = LegacyPort(raw, trace=LegacyTrace("COM1", LEGACY_MODES[0]))
        endpoint = Endpoint("LEGACY", "COM1", trace=port.trace)
        results = []

        class Events:
            def put(self, event):
                results.append(event)
                if event[2].startswith(LEGACY_RECOVERING):
                    raw.buf.extend(status)
                if len([e for e in results if e[1] is not None]) == 2:
                    stop.set()

        with patch("live_amp.open_endpoint", return_value=port), \
                patch.multiple("legacy_protocol", REPLY_TIMEOUT=.01, POLL_SPACING=0), \
                patch("live_amp.POLL_INTERVAL", .001):
            poll(stop, Events(), endpoint, queue.Queue(), queue.SimpleQueue())
        self.assertEqual(len([e for e in results if e[1] is not None]), 2)
        self.assertEqual(raw.out, [])
        self.assertIn("Fresh validated status restored", port.trace.report())

    def test_control_precheck_miss_never_sends_key(self):
        status = packet(flags=0x10, context=0)
        result, writes, report = self.run_worker([status, b"", status], "display")
        self.assertIsNotNone(result[-1][1])
        self.assertEqual(writes, [LEGACY_STATUS_REQUEST]*3)

    def test_two_missed_polls_stop_session(self):
        status = packet(flags=0x10, context=0)
        result, writes, report = self.run_worker([status, b"", b""])
        self.assertIsNone(result[-1][1])
        self.assertEqual(writes, [LEGACY_STATUS_REQUEST]*3)
        self.assertIn("Serial port closed", report)

    def test_changed_family_is_not_retried(self):
        status = packet(flags=0x10, context=0)
        other = packet(revision=0xa0, flags=0x80, context=0)
        result, writes, report = self.run_worker([status, other])
        self.assertIsNone(result[-1][1])
        self.assertIn("family changed", result[-1][2])
        self.assertEqual(writes, [LEGACY_STATUS_REQUEST]*2)

    def test_initial_silence_is_not_retried(self):
        result, writes, report = self.run_worker([b""])
        self.assertIsNone(result[-1][1])
        self.assertEqual(writes, [LEGACY_STATUS_REQUEST])


class WatchdogTests(unittest.TestCase):
    def monitor(self, last_status=100.0):
        feed = dict(stamp=last_status, established=True, events=queue.SimpleQueue(),
                    lights=queue.SimpleQueue(), thread=Mock())
        feed["thread"].is_alive.return_value = True
        endpoint = Endpoint("LEGACY", "COM1")
        m = SimpleNamespace(retired=[], feeds={"amp": feed}, endpoint=endpoint,
                            latest=("1K-FA",), pending="display", menu=None,
                            demo_due=None, demo_start=None, status=Mock(),
                            display=Mock(), disconnected=Mock(), panel=Mock(),
                            tick=Mock(), control_note=Mock(), connection_error=Mock())
        return m, feed

    def test_slow_command_blanks_stale_values_but_keeps_session(self):
        m, feed = self.monitor()
        with patch("live_amp.time.monotonic", return_value=102.0):
            Monitor.tick(m)
        m.display.assert_called_once_with(None, "Waiting for fresh legacy status…")
        m.disconnected.assert_not_called()
        self.assertEqual(feed["stamp"], 100.0)
        self.assertEqual(m.pending, "display")

    def test_recovery_does_not_extend_watchdog_forever(self):
        m, feed = self.monitor()
        feed["events"].put((101.1, None, LEGACY_RECOVERING + ": missing response", False))
        with patch("live_amp.time.monotonic", return_value=101.1):
            Monitor.tick(m)
        m.display.assert_called_once_with(None, LEGACY_RECOVERING + ": missing response", 101.1)
        self.assertEqual(feed["stamp"], 100.0)
        m.disconnected.assert_not_called()
        with patch("live_amp.time.monotonic", return_value=106.0):
            Monitor.tick(m)
        m.disconnected.assert_called_once_with("Status lost • reconnect manually")

    def test_fresh_command_result_restores_status(self):
        m, feed = self.monitor()
        s = ("1K-FA", "Standby", "RX")
        feed["events"].put((103.0, s, "Command unconfirmed", True))
        with patch("live_amp.time.monotonic", return_value=103.0):
            Monitor.tick(m)
        m.display.assert_called_once_with(s, "", 103.0)
        self.assertEqual(feed["stamp"], 103.0)
        self.assertIsNone(m.pending)
        m.control_note.configure.assert_called_once_with(text="Command unconfirmed")
        m.disconnected.assert_not_called()
