"""Regression checks for the single-amplifier remote dashboard and local login."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from browser_grant import BrowserGrant
from remote_auth import load_account, save_account
from remote_digest import DigestAccount
from remote_panel import RemotePanel
from remote_preferences import RemoteSettings, load_settings, save_settings
from remote_single import SingleRemote
from station_recovery import KnownAmp


class LoginChangeTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        here = Path(work.name)
        self.desk = SingleRemote.__new__(SingleRemote)
        self.desk.station = SimpleNamespace(single=True, menu_enabled=True)
        self.desk.monitor = SimpleNamespace()
        self.desk.grant_path = here / "live-browser-grant.json"
        self.desk.grant = BrowserGrant(KnownAmp("1027:24577:fixture", "2K-FA"), True, "192.168.0.22")
        self.desk.grant.save(self.desk.grant_path)
        self.panel = self.desk.panel = RemotePanel(self.desk, here/"remote-single.json", here/"remote-login.json")
        self.panel.refresh_login_label = Mock()
        self.panel.status = Mock()
        self.panel.allow_recovery = Mock()
        self.account = DigestAccount.create("operator", "Test1234")
        save_account(self.account, self.panel.login_path)
        self.settings = RemoteSettings(http_port=8945, auto_reconnect=True, allow_recovery=True)
        save_settings(self.settings, True, self.panel.settings_path)

    def change(self, mode, *, password="NewUser8", panel=None):
        with patch("remote_panel.messagebox.askyesnocancel", return_value=mode), \
             patch("remote_panel.messagebox.askyesno", return_value=True), \
             patch("remote_panel.messagebox.showerror") as error, \
             patch("remote_panel.simpledialog.askstring", side_effect=["other", password, password]):
            (panel or self.panel).configure_login()
            return error

    def assert_revoked(self):
        self.assertFalse(self.desk.grant_path.exists())
        self.assertIsNone(self.desk.grant)
        self.assertFalse(self.desk.station.menu_enabled)
        self.panel.allow_recovery.set.assert_called_with(False)
        saved = load_settings(True, self.panel.settings_path)
        self.assertFalse(saved.allow_recovery)
        self.assertTrue(saved.auto_reconnect)
        self.assertEqual(saved.http_port, 8945)

    def test_change_from_live_resets_saved_permissions(self):
        self.change(True).assert_not_called()
        self.assertEqual(load_account(self.panel.login_path).username, "other")
        self.assert_revoked()

    def test_remove_login_resets_power_as_well_as_browser(self):
        self.change(False).assert_not_called()
        self.assertIsNone(load_account(self.panel.login_path))
        self.assert_revoked()

    def test_replacing_shared_login_from_other_view(self):
        other = SimpleNamespace(station=SimpleNamespace(single=False),
                                monitor=SimpleNamespace(remote=self.desk))
        panel = RemotePanel(other, self.panel.settings_path.with_name("dual.json"), self.panel.login_path)
        panel.refresh_login_label = Mock()
        panel.status = Mock()
        self.change(True, panel=panel).assert_not_called()
        self.assert_revoked()

    def test_cancel_or_invalid_password_keeps_access_unchanged(self):
        self.change(None).assert_not_called()
        self.change(True, password="x").assert_called_once()
        self.assertEqual(load_account(self.panel.login_path), self.account)
        self.assertTrue(self.desk.grant_path.is_file())
        self.assertEqual(load_settings(True, self.panel.settings_path), self.settings)

    def test_other_listener_must_stop_before_account_change(self):
        self.desk.monitor.remote_server_guard = lambda: "Stop the other listener"
        self.change(True).assert_called_once()
        self.assertEqual(load_account(self.panel.login_path), self.account)
        self.assertTrue(self.desk.grant_path.is_file())

    def test_long_passphrases_round_trip(self):
        for length in (11, 16, 64, 128):
            saved = DigestAccount.create("example", "Z" * length)
            save_account(saved, self.panel.login_path)
            self.assertEqual(load_account(self.panel.login_path), saved)
        with self.assertRaises(ValueError):
            DigestAccount.create("example", "Z" * 129)


class QueuedLoginTests(unittest.TestCase):
    def test_disconnect_cancels_queued_control_before_dispatch(self):
        import json
        import threading
        from urllib.request import Request, urlopen
        from urllib.error import HTTPError
        from remote_gateway import Gateway
        from test_remote_gateway import RemoteTests
        from test_remote_digest import USER, PASSWORD, form_proof

        station = RemoteTests()
        with patch("test_remote_gateway.Gateway",
                   side_effect=lambda **kw: Gateway(account=DigestAccount.create(USER, PASSWORD), **kw)):
            station.setUp()
        self.addCleanup(station.cleanup_station)
        g = station.gateway

        def call(path, authorization="", body=None):
            req = Request(g.url+path, data=json.dumps(body).encode() if body is not None else None,
                          headers={"Authorization": authorization, "Content-Type": "application/json"})
            try:
                response = urlopen(req, timeout=5)
            except HTTPError as exc:
                response = exc
            with response:
                return response.status, response.headers, response.read()

        status, _, data = call("api/v1/auth/start", body={})
        self.assertEqual(status, 200)
        status, _, data = call("api/v1/auth/finish", body=form_proof(json.loads(data)))
        self.assertEqual(status, 200)
        auth = "Bearer " + json.loads(data)["token"]
        station.arm()
        station.paused.set()
        try:
            revision = station.hub.read()["revision"]
            result = []
            payload = dict(target="A", action="input", revision=revision)
            t = threading.Thread(target=lambda: result.append(call("api/v1/control", auth, payload)[0]))
            t.start()
            station.wait(lambda: not station.hub.requests.empty())
            self.assertEqual(call("api/v1/auth/logout", auth, {})[0], 200)
        finally:
            station.paused.clear()
        t.join(5)
        self.assertEqual(result, [401])
        self.assertFalse(station.bench.ports["A"].keys)


class ModelBoundaryTests(unittest.TestCase):
    def test_live_browser_and_raw_tcp_across_status_formats(self):
        import threading
        import time
        from amp_connection import Endpoint, parse_status
        from remote_gateway import RemoteHub
        from remote_single import SingleStation
        from status_diagnostics import StatusHistory
        from test_status_frame_matrix import EXPECTED, modern_formats, fixture

        for wire, extended in modern_formats():
            with self.subTest(model=wire, extended=extended):
                frame = fixture(wire, extended)
                status = parse_status(frame)
                history = StatusHistory("simulation")
                history.record(frame, status)
                feed = dict(thread=threading.current_thread(), stop=threading.Event(),
                            established=True, stamp=time.monotonic())
                monitor = SimpleNamespace(feeds={"amp": feed}, endpoint=Endpoint("USB", "TEST"),
                    latest=status, status_history=history, pending=None, menu=None, tune_lit=False)
                station = SingleStation(monitor)
                station.sync()
                hub = RemoteHub()
                hub.set_controls(True, True)
                hub.tick(station)
                data = hub.read()
                amp = data["amplifiers"]["A"]
                self.assertEqual(amp["model"], EXPECTED[wire])
                self.assertEqual(amp["level"], "L")
                self.assertEqual(amp["level_label"], {"10T":"HALF", "10K":"L"}.get(wire, "LOW"))
                self.assertEqual(amp["rf_scale_w"], 1000 if wire == "10K" else 200)
                self.assertEqual(amp["rf_drive"], wire != "10K")
                self.assertIsNone(data["amplifiers"]["B"])
                if wire in ("13K", "15K", "20K", "15T"):
                    self.assertIn("input", data["allowed"]["A"])
                    self.assertIn("input", data["raw_allowed"]["A"])
                    self.assertEqual(hub.raw_status("A"), frame)
                elif wire == "10T":
                    self.assertEqual(data["allowed"]["A"], ["display"])
                    self.assertEqual(data["raw_allowed"]["A"], ["display"])
                    self.assertEqual(hub.raw_status("A"), frame)
                else:
                    self.assertFalse(data["allowed"]["A"])
                    self.assertFalse(data["raw_allowed"]["A"])
                    self.assertIsNone(hub.raw_status("A"))
                    self.assertFalse(data["control_enabled"])
                    self.assertIn("monitor only", data["control_note"].lower())
                    hub.set_controls(False)
                    hub.tick(station)
                    self.assertIn("monitor only", hub.read()["control_note"].lower())
                    hub.set_controls(True, True)
                feed["stamp"] -= 10
                station.sync()
                hub.tick(station)
                self.assertIsNone(hub.read()["amplifiers"]["A"])
                self.assertFalse(hub.read()["allowed"]["A"])
                self.assertIsNone(hub.raw_status("A"))
                hub.close()


class CandidateBundleTests(unittest.TestCase):
    def test_instructions_are_available_at_archive_root(self):
        from package_v52 import copy_guides, DOCS
        with TemporaryDirectory() as out:
            root = Path(out)
            copy_guides(root)
            for source in DOCS:
                self.assertEqual((root / Path(source).name).read_bytes(), Path(source).read_bytes())
            self.assertTrue((root / "REMOTE-PREVIEW.md").is_file())
