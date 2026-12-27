"""Offline regression coverage for front-panel access during alarm conditions."""
import queue
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from amp_connection import REQUEST, control_allowed, parse_status, perform_control
from amp_menu import AmpMenu
from live_amp import TuneLight
from test_amp_connection import fake_port
from test_amp_menu import screen_frame
from test_live_amp import EXAMPLE, frame


class FrontPanelAlarmRegression(unittest.TestCase):
    def test_menu_status_alarm_does_not_block_hardware_key(self):
        for model in (b"13K", b"15K", b"20K"):
            for mode in (b"S,R", b"O,R"):
                for flags in (b"W,N", b"N,A", b"W,A"):
                    data = frame(EXAMPLE.replace(b"20K", model).replace(b"S,R", mode).replace(b"N,N", flags))
                    status = parse_status(data)
                    for action, code in (("set", 17), ("left", 15), ("right", 16), ("cat", 14)):
                        with self.subTest(model=model, mode=mode, flags=flags, action=action):
                            self.assertTrue(control_allowed(action, status))
                            ack = bytes((170, 170, 170, 1, code, code))
                            port = fake_port(data, ack, data)
                            _, note = perform_control(port, action, threading.Event(), time.monotonic()+2,
                                                      cancelled=threading.Event())
                            self.assertIn("Acknowledged", note)
                            self.assertEqual([c.args[0] for c in port.write.call_args_list],
                                             [REQUEST, bytes((85,85,85,1,code,code)), REQUEST])

    def test_main_ordinary_keys_remain_available_in_alarm(self):
        for mode in (b"S,R", b"O,R"):
            status = parse_status(frame(EXAMPLE.replace(b"S,R", mode).replace(b"N,N", b"W,A")))
            for action in ("input", "antenna", "band_down", "band_up", "power", "power_off", "display"):
                self.assertTrue(control_allowed(action, status), (mode, action))
            self.assertFalse(control_allowed("operate", status))
            self.assertFalse(control_allowed("tune", status))
        tx = parse_status(frame(EXAMPLE.replace(b"S,R", b"O,T")))
        for action in ("set", "left", "right", "cat", "input", "antenna", "band_up", "power_off"):
            self.assertFalse(control_allowed(action, tx))

    def test_failed_lcd_read_does_not_lock_menu_keys(self):
        session = {}
        menu = SimpleNamespace(monitor=SimpleNamespace(feeds={"amp": session}, pending=None,
                            latest=parse_status(frame(EXAMPLE.replace(b"N,N", b"W,A")))),
                            session=session, cancelled=threading.Event(),
                            physical=SimpleNamespace(get=lambda: False), last_frame=None, failed=True)
        self.assertTrue(AmpMenu.can_press(menu))
        menu.monitor.pending = "set"
        self.assertFalse(AmpMenu.can_press(menu))

    def test_physical_tune_state_mirrors_without_software_key(self):
        from amp_connection import parse_lcd
        updates = queue.SimpleQueue()
        light = TuneLight(updates)
        status = parse_status(frame(EXAMPLE))
        with patch("live_amp.read_lcd", return_value=parse_lcd(screen_frame(flags=0xb801))):
            light.observe(Mock(), status)
        self.assertTrue(updates.get_nowait()[0])
        with patch("live_amp.read_lcd", return_value=parse_lcd(screen_frame(flags=0xf801))):
            light.next_read = 0
            light.observe(Mock(), status)
        self.assertFalse(updates.get_nowait()[0])

    def test_read_only_worker_tracks_hardware_and_delivers_set_in_alarm(self):
        from amp_connection import Endpoint
        from live_amp import poll
        from test_front_panel import SimulatedAmp
        amp = SimulatedAmp()
        amp.data = EXAMPLE.replace(b"N,N", b"W,A")
        # A physical TUNE key is represented by a changed LCD flag, not a key
        # command from the app. The worker owns the private simulated port.
        amp.screen = screen_frame("Standby", flags=0xb801)
        stop, events, commands, lights = threading.Event(), queue.Queue(), queue.Queue(), queue.Queue()
        worker = threading.Thread(target=poll, args=(stop, events, Endpoint("USB", "SIMULATED"),
                                                    commands, lights), daemon=True)
        with patch("live_amp.open_endpoint", return_value=amp):
            worker.start()
            try:
                stamp, status, _, _ = events.get(timeout=3)
                self.assertEqual(status[-1], "W / A")
                self.assertEqual(lights.get(timeout=3)[0], True)
                self.assertEqual(amp.keys, [])
                amp.screen = screen_frame("Standby")
                self.assertEqual(lights.get(timeout=3)[0], False)
                commands.put(("set", time.monotonic()+2, threading.Event(), status, False))
                while True:
                    event = events.get(timeout=3)
                    if event[3]:
                        self.assertIn("Acknowledged SET", event[2])
                        break
                self.assertEqual(amp.keys, [bytes.fromhex("555555011111")])
            finally:
                stop.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())

    def test_read_failure_is_unknown_not_false_off(self):
        from amp_connection import parse_lcd
        updates = queue.SimpleQueue()
        light = TuneLight(updates)
        light.screen_read(parse_lcd(screen_frame(flags=0xb801)))
        self.assertTrue(updates.get_nowait()[0])
        light.screen_read(None)
        self.assertIsNone(updates.get_nowait()[0])
        self.assertIsNone(light.lit)
        light.screen_read(parse_lcd(screen_frame(flags=0xf801)))
        self.assertFalse(updates.get_nowait()[0])

    def test_monitor_queues_one_tune_without_modal_confirmation(self):
        from live_amp import Monitor
        session = {"commands": queue.Queue()}
        status = parse_status(frame(EXAMPLE.replace(b"N,N", b"S,N")))
        monitor = SimpleNamespace(feeds={"amp": session}, latest=status, menu=None,
                                  pending=None, tune_lit=True, legacy_streaming=lambda: False,
                                  control_note=Mock(), refresh_controls=Mock())
        monitor.auto_tune_reason = lambda: Monitor.auto_tune_reason(monitor)
        monitor.queue_control = lambda *args: Monitor.queue_control(monitor, *args)
        with patch("live_amp.messagebox.askyesno") as confirm, patch("live_amp.messagebox.showinfo") as info:
            self.assertTrue(Monitor.auto_tune(monitor))
            Monitor.auto_tune(monitor)  # A pending request cannot enqueue another key.
        confirm.assert_not_called()
        info.assert_not_called()
        action, expires, cancel, expected, physical = session["commands"].get_nowait()
        self.assertEqual(action, "tune")
        self.assertEqual(expected[-1], "S / N")
        self.assertTrue(session["commands"].empty())

    def test_worker_tune_swr_warning_sends_only_single_key(self):
        from amp_connection import Endpoint
        from live_amp import poll
        from test_front_panel import SimulatedAmp
        amp = SimulatedAmp()
        amp.data = EXAMPLE.replace(b"N,N", b"S,N")
        amp.light_on_tune = True
        stop, events, commands, lights = threading.Event(), queue.Queue(), queue.Queue(), queue.Queue()
        worker = threading.Thread(target=poll, args=(stop, events, Endpoint("USB", "SIMULATED"),
                                                    commands, lights), daemon=True)
        with patch("live_amp.open_endpoint", return_value=amp):
            worker.start()
            try:
                _, status, _, _ = events.get(timeout=3)
                commands.put(("tune", time.monotonic()+2, None, status, False))
                while True:
                    event = events.get(timeout=3)
                    if event[3]:
                        self.assertEqual(event[2], "TUNE acknowledged")
                        self.assertEqual(event[1][-1], "S / N")
                        break
                while True:
                    lit, note = lights.get(timeout=3)
                    if lit:
                        self.assertEqual(note, "TUNE light ON")
                        break
                self.assertEqual(amp.keys, [bytes.fromhex("555555010909")])
            finally:
                stop.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())

    def test_no_synthetic_warning_for_missing_or_unlit_tune_indicator(self):
        from amp_connection import parse_lcd
        updates = queue.SimpleQueue()
        light = TuneLight(updates)
        light.screen_read(parse_lcd(screen_frame(flags=0xf801)))
        self.assertEqual(updates.get_nowait(), (False, ""))
        light.start()
        with patch("live_amp.time.monotonic", return_value=time.monotonic()+10):
            light.screen_read(parse_lcd(screen_frame(flags=0xf801)))
            self.assertTrue(updates.empty())
            light.screen_read(None)
        self.assertEqual(updates.get_nowait(), (None, ""))

    def test_lcd_retry_restores_display_without_touching_keys(self):
        from amp_connection import parse_lcd
        session = {"commands": queue.Queue()}
        status = parse_status(frame(EXAMPLE))
        answers = queue.SimpleQueue()
        answers.put((10., None))
        menu = SimpleNamespace(monitor=SimpleNamespace(latest=status, pending=None, feeds={"amp":session},
                                  tune_lit=False, auto_tune_reason=lambda: ""), session=session, cancelled=threading.Event(),
                    replies=answers, next_request=0., last_frame=None, screen=None, failed=False,
                    physical=SimpleNamespace(get=lambda: False), last_state=None, draw=Mock(),
                    heading=Mock(), state_label=Mock(), auto_tune=Mock(), retry=Mock(), clear_alarm_log=Mock(), keys={})
        menu.can_press = lambda: AmpMenu.can_press(menu)
        menu.can_bypass = lambda: AmpMenu.can_bypass(menu)
        menu.can_clear_alarm_log = lambda: AmpMenu.can_clear_alarm_log(menu)
        with patch("amp_menu.time.monotonic", return_value=10.):
            AmpMenu.update_panel(menu)
        self.assertTrue(menu.failed)
        self.assertTrue(menu.can_press())
        self.assertTrue(session["commands"].empty())
        with patch("amp_menu.time.monotonic", return_value=11.1):
            AmpMenu.update_panel(menu)
        action, replies, *_ = session["commands"].get_nowait()
        self.assertEqual(action, "lcd")
        screen = parse_lcd(screen_frame("SETUP"))
        replies.put((11.2, screen))
        with patch("amp_menu.time.monotonic", return_value=11.2):
            AmpMenu.update_panel(menu)
        self.assertFalse(menu.failed)
        self.assertEqual(menu.last_frame, 11.2)
        menu.draw.assert_called_with(screen)
