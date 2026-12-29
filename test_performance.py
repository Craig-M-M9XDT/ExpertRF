"""Regression tests for receive scheduling and display deduplication."""
import queue
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from amp_connection import Endpoint, parse_status
from live_amp import poll
from test_live_amp import EXAMPLE, frame


class PerformanceTests(unittest.TestCase):
    def test_menu_lcd_requests_cannot_starve_status_poll(self):
        stop, events, commands, lights = (
            threading.Event(), queue.Queue(), queue.Queue(), queue.Queue()
        )
        status = parse_status(frame(EXAMPLE))
        clock = [0.0]
        order = []
        for _ in range(6):
            commands.put(("lcd", queue.Queue(), threading.Event(), status[0], False))

        def lcd(_port):
            order.append("lcd")
            clock[0] += .09
            if not commands.qsize():
                stop.set()
            return SimpleNamespace(tune_lit=False)

        def read(_port, _trace=None):
            order.append("status")
            clock[0] += .01
            return status

        with patch("live_amp.time.monotonic", side_effect=lambda: clock[0]), \
                patch("live_amp.open_endpoint", return_value=Mock()), \
                patch("live_amp.read_lcd", side_effect=lcd), \
                patch("live_amp.read_status", side_effect=read):
            poll(stop, events, Endpoint("USB", "SIM"), commands, lights)
        self.assertIn("status", order[:-1], order)
        self.assertLessEqual(order.index("status"), 1)
        self.assertTrue(all(event[1] == status for event in list(events.queue)))

    def test_fast_poll_only_for_responsive_supported_direct_usb_tx(self):
        from live_amp import telemetry_interval
        tx = parse_status(frame(EXAMPLE.replace(b"S,R", b"O,T")))
        self.assertEqual(telemetry_interval(Endpoint("USB", "SIM"), tx, .03), .125)
        for transport in ("LAN", "LEGACY"):
            self.assertEqual(telemetry_interval(Endpoint(transport, "SIM"), tx, .03), .2)
        for updated in (parse_status(frame(EXAMPLE)), tx[:-1] + ("S / N",),
                        ("1.5K-Taurus",) + tx[1:], None):
            self.assertEqual(telemetry_interval(Endpoint("USB", "SIM"), updated, .03), .2)
        self.assertEqual(telemetry_interval(Endpoint("USB", "SIM"), tx, .09), .2)

    def test_real_worker_poll_cadence_is_bounded(self):
        def simulate(transport, rx=False, delay=.03):
            stop, events, lights = threading.Event(), queue.Queue(), queue.Queue()
            clock = [0.0]
            starts = []
            status = parse_status(frame(EXAMPLE if rx else EXAMPLE.replace(b"S,R", b"O,T")))

            class NoCommands:
                def get(self, timeout):
                    clock[0] += timeout
                    raise queue.Empty
                def empty(self):
                    return True

            def read(_port, _trace=None):
                starts.append(clock[0])
                clock[0] += delay
                if len(starts) == 12:
                    stop.set()
                return status

            with patch("live_amp.time.monotonic", side_effect=lambda: clock[0]), \
                    patch("live_amp.open_endpoint", return_value=Mock()), \
                    patch("live_amp.read_status", side_effect=read), \
                    patch("live_amp.TuneLight.observe"):
                poll(stop, events, Endpoint(transport, "SIM"), NoCommands(), lights)
            return [next_-start for start,next_ in zip(starts, starts[1:])]

        for transport, rx, delay, expected in (
            ("USB", False, .03, .125), ("USB", True, .03, .2),
            ("LAN", False, .03, .2), ("USB", False, .09, .2),
            ("USB", False, .24, .26),
        ):
            with self.subTest(transport=transport, rx=rx, delay=delay):
                for interval in simulate(transport, rx, delay):
                    self.assertAlmostEqual(interval, expected)

    def test_widget_updates_send_only_changes_and_preserve_transitions(self):
        from display_updates import DisplayUpdates
        ui, label, button = DisplayUpdates(), Mock(), Mock()
        for _ in range(100):
            ui.configure(label, text="RX", foreground="green")
            ui.enabled(button, True)
        label.configure.assert_called_once_with(text="RX", foreground="green")
        button.state.assert_called_once_with(["!disabled"])
        ui.configure(label, text="TX", foreground="red")
        ui.enabled(button, False)
        ui.configure(label, text="TX", foreground="red")
        ui.enabled(button, False)
        self.assertEqual(label.configure.call_count, 2)
        self.assertEqual(button.state.call_count, 2)
        ui.configure(label, text="—", foreground="red")
        label.configure.assert_called_with(text="—")
        ui.enabled(button, True)
        button.state.assert_called_with(["!disabled"])

    def test_frame_timing_is_passive_and_diagnostics_are_preserved(self):
        from amp_connection import read_status, REQUEST
        from status_diagnostics import StatusHistory
        from test_amp_connection import fake_port
        port = fake_port(frame(EXAMPLE))
        history = StatusHistory("SIM")
        with patch("amp_connection.time.perf_counter", side_effect=[1., 1.037]):
            read_status(port, history)
        self.assertAlmostEqual(history.latest().elapsed_ms, 37)
        self.assertIn("Host status exchange: 37.0 ms", history.latest().details())
        port.write.assert_called_once_with(REQUEST)
        self.assertEqual(history.latest().frame, frame(EXAMPLE))

    def test_resize_requests_coalesce_and_are_cancelled(self):
        from analogue_meters import AnalogueMeter
        meter = SimpleNamespace(resize_job=None, after=Mock(return_value="job"),
                                redraw=Mock(), _flush_redraw=Mock(), after_cancel=Mock())
        for _ in range(20):
            AnalogueMeter.queue_redraw(meter)
        meter.after.assert_called_once_with(40, meter._flush_redraw)
        AnalogueMeter.cancel_redraw(meter)
        meter.after_cancel.assert_called_once_with("job")
        self.assertIsNone(meter.resize_job)
        meter.resize_job = "next"
        AnalogueMeter._flush_redraw(meter)
        self.assertIsNone(meter.resize_job)
        meter.redraw.assert_called_once_with()
        meter.after_cancel.assert_called_once_with("job")
