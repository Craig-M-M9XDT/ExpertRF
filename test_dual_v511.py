"""Dual port regressions against the current protocol and conservative controls."""
import os
import time
import unittest
from unittest.mock import Mock
from amp_connection import read_status, parse_status
from dual_amp import (Contacts, Device, Station, allowed, dual_control_allowed,
                      validate_choices)
from status_diagnostics import StatusHistory
from test_status_frame_matrix import fixture, modern_formats, Reply, POLL
from live_amp import Monitor
from dual_panel import DualDesk

class IntegrationTests(unittest.TestCase):
    def test_all_current_status_formats_and_separate_diagnostics(self):
        for model, extended in modern_formats():
            with self.subTest(model=model, extended=extended):
                packet = fixture(model, extended)
                port = Reply(packet, 73)
                trace = StatusHistory("A")
                result = read_status(port, trace, extended=True)
                self.assertEqual(result[:16], parse_status(packet))
                self.assertEqual(len(result), 19 if model == "20K" else 16)
                self.assertEqual(trace.latest().status, result[:16])
                self.assertEqual(port.writes, [POLL])

    def test_independent_default_and_monitor_only_model_controls(self):
        self.assertFalse(Station().paired)
        for model, extra in modern_formats():
            status = parse_status(fixture(model, extra), extended=True)
            for action in ("operate", "power", "display", "power_off"):
                self.assertEqual(dual_control_allowed(action, status),
                                 model in ("13K", "15K", "20K", "15T") or (model=="10T" and action=="display"))
            self.assertFalse(allowed("AB", "operate", {"A": status, "B": status}, False))
            self.assertFalse(dual_control_allowed("tune", status))
            self.assertFalse(dual_control_allowed("clear_alarm_log", status))

    def test_no_relaxing_dual_interlocks(self):
        status = parse_status(fixture("20K", True), extended=True)
        for warn in ("S", "H"):
            changed = status[:15] + (warn + " / N",) + status[16:]
            for key in ("operate", "power", "input", "antenna", "power_off"):
                self.assertFalse(dual_control_allowed(key, changed))
        operating = status[:1] + ("Operate",) + status[2:]
        self.assertTrue(dual_control_allowed("standby", operating))
        self.assertFalse(dual_control_allowed("power", operating))
        tx = status[:2] + ("TX",) + status[3:]
        self.assertFalse(dual_control_allowed("display", tx))
        self.assertFalse(allowed("AB", "operate", {"A": status, "B": tx}, True))

    def test_mac_alias_and_duplicate_usb_identity(self):
        with self.assertRaises(ValueError):
            validate_choices({"A": Device("COM19"), "B": Device("com19")})
        with self.assertRaises(ValueError):
            validate_choices({"A": Device("COM19", "ABC", vid=1, pid=2),
                              "B": Device("COM21", "ABC", vid=1, pid=2)})
        if os.name != "nt":
            with self.assertRaises(ValueError):
                validate_choices({"A": Device("/dev/cu.usbserial-test"),
                                  "B": Device("/dev/tty.usbserial-test")})
    
    def test_malformed_bridge_status_cannot_arm(self):
        bridge = Contacts()
        now = time.monotonic()
        bridge.feed(b"CO1,1,0,0,0,0\r\n", now)
        self.assertEqual(bridge.state(now), (1,0,0,0,0))
        bridge.feed(b"CO1,1,0,0,0,0" + b" "*60 + b"\n", now)
        self.assertIsNone(bridge.state(now))
        bridge.feed(b"CO1,1,0,0,0,0\n", now)
        self.assertIsNone(bridge.state(now+3))

    def test_single_connect_and_wake_guard(self):
        monitor = Mock()
        desk = Mock()
        desk.bench = None
        desk.station.busy.side_effect = lambda role: role == "B"
        monitor.connection_guard = lambda endpoint: DualDesk.single_guard(desk, endpoint)
        Monitor.begin_connection(monitor, Mock())
        monitor.start_feed.assert_not_called()
        monitor.connection_error.configure.assert_called_once()
        monitor.wake_endpoint.transport = "USB"
        monitor.wake_model = "2K-FA"
        monitor.retired = []
        monitor.feeds = {}
        monitor.transport.get.return_value = "USB / serial"
        monitor.port.get.return_value = "COM19"
        monitor.wake_endpoint.address = "COM19"
        self.assertFalse(Monitor.can_wake(monitor))
