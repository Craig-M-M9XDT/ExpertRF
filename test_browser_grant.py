from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
from browser_grant import BrowserGrant
from station_recovery import KnownAmp
from remote_single import SingleRemote
from remote_panel import RemotePanel
from dual_amp import Device
from amp_connection import Endpoint

class BrowserGrantTests(unittest.TestCase):
    def test_persistence_exact_device_and_peer(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"grant.json"
            known=KnownAmp("1027:24577:abcd","2K-FA")
            grant=BrowserGrant(known,True,"192.168.3.218")
            grant.save(path)
            self.assertEqual(BrowserGrant.load(path),grant)
            with self.assertRaises(ValueError): BrowserGrant(known,False,"8.8.8.8")
            path.write_text('{"usb_id":"1027:24577:abcd","model":"2K-FA","menu":true,"raw_peer":"0.0.0.0"}')
            self.assertIsNone(BrowserGrant.load(path))

    def test_only_verified_same_enrolled_amp_rearms(self):
        with TemporaryDirectory() as d:
            r=SingleRemote.__new__(SingleRemote)
            r.enrollment_path=Path(d)/"amp.json"
            known=KnownAmp("1027:24577:abcd","2K-FA")
            known.save(r.enrollment_path)
            r.grant=BrowserGrant(known)
            r.grant_scan_at=0;r.grant_feed=None;r.grant_device=None
            r.monitor=SimpleNamespace(endpoint=Endpoint("USB","COM19"),feeds={"amp":{}})
            r.station=SimpleNamespace(current=lambda:{"A":("2K-FA",)})
            dev=Device("COM19","abcd","",1027,24577)
            with patch("remote_single.devices",return_value=[dev]):
                self.assertTrue(r.grant_matches(force=True))
                r.monitor.feeds["amp"]={}
                self.assertTrue(r.grant_matches(force=True))
                r.monitor.endpoint=Endpoint("LAN","192.168.1.22")
                self.assertFalse(r.grant_matches(force=True))
                r.monitor.endpoint=Endpoint("USB","COM20")
                self.assertFalse(r.grant_matches(force=True))
            r.monitor.endpoint=Endpoint("USB","COM19")
            with patch("remote_single.devices",return_value=[Device("COM19","other","",1027,24577)]):
                self.assertFalse(r.grant_matches(force=True))
            with patch("remote_single.devices",return_value=[dev,Device("COM21","abcd","",1027,24577)]):
                self.assertFalse(r.grant_matches(force=True))

    def test_owner_restores_only_granted_raw_ip_and_menu_after_disconnect(self):
        from remote_gateway import RemoteHub
        known=KnownAmp("1027:24577:abcd","2K-FA")
        station=SimpleNamespace(menu_enabled=False,links={},paired=False)
        desk=SimpleNamespace(station=station,grant=BrowserGrant(known,True,"192.168.3.218"),
                             grant_matches=Mock(return_value=True),bench=None)
        panel=RemotePanel.__new__(RemotePanel)
        panel.desk=desk; panel.identity=None; panel.control=Mock();panel.raw_control=Mock()
        panel.raw_button=Mock();panel.show_status=Mock()
        panel.gateway=SimpleNamespace(login=True,hub=RemoteHub(),raw_peer="192.168.3.218",raw_addresses={"A":("192.168.3.61",4001)})
        panel.gateway.hub.tick=Mock()
        panel.tick()
        self.assertTrue(panel.gateway.hub.control)
        self.assertTrue(panel.gateway.hub.raw_control)
        self.assertTrue(station.menu_enabled)
        desk.grant_matches.return_value=False
        panel.tick()
        self.assertFalse(panel.gateway.hub.control)
        self.assertFalse(panel.gateway.hub.raw_control)
        self.assertFalse(station.menu_enabled)
        desk.grant_matches.return_value=True
        panel.gateway.raw_peer="192.168.3.219"
        panel.tick()
        self.assertTrue(panel.gateway.hub.control)
        self.assertFalse(panel.gateway.hub.raw_control)
        self.assertTrue(station.menu_enabled)
        panel.gateway.raw_peer="192.168.3.218"
        panel.tick()
        self.assertTrue(panel.gateway.hub.raw_control)
