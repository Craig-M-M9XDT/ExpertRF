"""Offline acceptance checks using hardware-confirmed 2K-FA wake evidence."""
import queue
import threading
import unittest
from unittest.mock import Mock, patch
from amp_connection import Endpoint, parse_status, REQUEST, open_woken_endpoint
from live_amp import poll, Monitor

# Exact USB reply reported by M9XDT's physical wake test, 2026-12-29.
CAPTURE = bytes.fromhex("AA AA AA 43 2C 32 30 4B 2C 53 2C 52 2C 78 2C 31 2C 30 39 2C 31 61 2C 30 72 2C 48 2C 30 30 30 30 2C 20 30 2E 30 30 2C 20 30 2E 30 30 2C 20 30 2E 30 2C 20 30 2E 30 2C 20 20 30 2C 20 20 30 2C 20 20 30 2C 4E 2C 4E 2C 14 0D 2C 0D 0A")
ENDPOINT = Endpoint("USB", "COM19")

class Port:
    def __init__(self, reply=b"", fail=None):
        self.events=[]; self.reply=reply; self.fail=fail
    def __setattr__(self, name, value):
        if name in ("dtr","rts"):
            self.events.append((name,value))
            if self.fail == (name,value):
                raise OSError("line error")
        object.__setattr__(self,name,value)
    def reset_input_buffer(self): self.events.append(("clear",))
    def write(self,b): self.events.append(("write",b)); return len(b)
    def read(self,n):
        part,self.reply=self.reply[:n],self.reply[n:]
        return part
    def close(self): self.events.append(("close",))

class WakeTests(unittest.TestCase):
    def test_exact_physical_capture_and_pulse(self):
        wake,verify=Port(),Port(CAPTURE)
        stop=Mock(spec=threading.Event); stop.is_set.return_value=False; stop.wait.return_value=False
        with patch("amp_connection.open_endpoint",side_effect=[wake,verify]) as opened:
            p,s=open_woken_endpoint(ENDPOINT,stop,expected_model="2K-FA")
        self.assertIs(p,verify)
        self.assertEqual(s,parse_status(CAPTURE))
        self.assertEqual(opened.call_args_list[0].args,(ENDPOINT,))
        self.assertEqual(opened.call_count,2)
        self.assertEqual(wake.events,[("dtr",True),("dtr",False),("rts",True),("dtr",True),("rts",False),("close",)])
        self.assertEqual([c.args[0] for c in stop.wait.call_args_list],[.3,1.])
        self.assertEqual(verify.events,[("clear",),("write",REQUEST)])
    def test_failure_releases_handle_without_verification(self):
        wake=Port(fail=("rts",True)); stop=Mock(spec=threading.Event)
        stop.is_set.return_value=False; stop.wait.return_value=False
        with patch("amp_connection.open_endpoint",return_value=wake) as opened:
            with self.assertRaises(OSError): open_woken_endpoint(ENDPOINT,stop,expected_model="2K-FA")
        self.assertEqual(opened.call_count,1)
        self.assertEqual(wake.events[-1],("close",))
    def test_cancel_before_wake_no_open(self):
        stop=threading.Event(); stop.set()
        with patch("amp_connection.open_endpoint") as opened:
            with self.assertRaises(ValueError): open_woken_endpoint(ENDPOINT,stop,expected_model="2K-FA")
            opened.assert_not_called()
    def test_cancel_during_pulse_no_verify(self):
        wake=Port()
        stop=Mock(spec=threading.Event); stop.is_set.return_value=False; stop.wait.side_effect=[False,True]
        with patch("amp_connection.open_endpoint",return_value=wake) as opened:
            with self.assertRaises(ValueError): open_woken_endpoint(ENDPOINT,stop,expected_model="2K-FA")
        self.assertEqual(opened.call_count,1)
        self.assertEqual(wake.events[-3:],[("rts",False),("dtr",False),("close",)])
    def test_unsupported_transport(self):
        for endpoint in (Endpoint("LAN","192.168.1.20"),Endpoint("LEGACY","COM19")):
            with patch("amp_connection.open_endpoint") as opened:
                with self.assertRaises(ValueError): open_woken_endpoint(endpoint,threading.Event(),expected_model="2K-FA")
                opened.assert_not_called()
    def test_status_retry_does_not_repeat_pulse(self):
        wake, verify = Port(), Port()
        stop=Mock(spec=threading.Event); stop.is_set.return_value=False; stop.wait.return_value=False
        with patch("amp_connection.open_endpoint",side_effect=[wake,verify]) as opened, patch("amp_connection.read_status",side_effect=[ValueError("no status"),parse_status(CAPTURE)]):
            p,status=open_woken_endpoint(ENDPOINT,stop,expected_model="2K-FA")
        self.assertIs(p,verify)
        self.assertEqual(status[0],"2K-FA")
        self.assertEqual(opened.call_count,2)
        self.assertEqual(wake.events.count(("dtr",True)),2)

    def test_cross_model_fresh_status_required(self):
        for wire, model in ((b"13K","1.3K-FA"), (b"15K","1.5K-FA"), (b"20K","2K-FA"),
                            (b"15T","1.5K-Taurus"), (b"10T","1.0K-Taurus")):
            for ending in (b"\r\n", b",\r\n"):
                with self.subTest(model=model, ending=ending):
                    data=CAPTURE[4:71].replace(b"20K",wire)
                    raw=CAPTURE[:4]+data+sum(data).to_bytes(2,"little")+ending
                    wake,verify=Port(),Port(raw)
                    stop=Mock(spec=threading.Event); stop.is_set.return_value=False; stop.wait.return_value=False
                    with patch("amp_connection.open_endpoint",side_effect=[wake,verify]) as opened:
                        handle,status=open_woken_endpoint(ENDPOINT,stop,expected_model=model)
                    self.assertEqual(status[0],model)
                    self.assertIs(handle,verify)
                    self.assertEqual(wake.events,[("dtr",True),("dtr",False),("rts",True),("dtr",True),("rts",False),("close",)])
                    self.assertEqual(verify.events,[("clear",),("write",REQUEST)])
                    self.assertEqual(opened.call_count,2)

    def test_unknown_and_legacy_models_rejected_before_open(self):
        for model in ("1.0K-Taurus?", "1K-FA", "unknown", None):
            with patch("amp_connection.open_endpoint") as opened:
                with self.assertRaises(ValueError):
                    open_woken_endpoint(ENDPOINT,threading.Event(),expected_model=model)
                opened.assert_not_called()

    def test_wrong_model_closes_without_controls(self):
        wake,verify=Port(),Port(); stop=Mock(spec=threading.Event)
        stop.is_set.return_value=False; stop.wait.return_value=False
        changed=list(parse_status(CAPTURE)); changed[0]="1.5K-FA"
        with patch("amp_connection.open_endpoint",side_effect=[wake,verify]), patch("amp_connection.read_status",return_value=tuple(changed)):
            with self.assertRaisesRegex(ValueError,"model"): open_woken_endpoint(ENDPOINT,stop,expected_model="2K-FA")
        self.assertEqual(verify.events,[("close",)])
    def test_worker_handoff_reuses_verified_handle(self):
        port=Port()
        stop=threading.Event()
        class Events(queue.SimpleQueue):
            def put(inner,entry):
                super().put(entry)
                stop.set()
        events=Events()
        with patch("live_amp.open_woken_endpoint",return_value=(port,parse_status(CAPTURE))) as wake, patch("live_amp.open_endpoint") as normal:
            poll(stop,events,ENDPOINT,queue.Queue(),queue.SimpleQueue(),None,"2K-FA")
        self.assertEqual(events.get()[1],parse_status(CAPTURE))
        wake.assert_called_once()
        normal.assert_not_called()
        self.assertEqual(port.events,[("close",)])
    def test_ordinary_connect_never_wakes(self):
        stop=threading.Event(); stop.set()
        with patch("live_amp.open_endpoint",return_value=Port()) as normal, patch("live_amp.open_woken_endpoint") as wake:
            poll(stop,queue.SimpleQueue(),ENDPOINT,queue.Queue(),queue.SimpleQueue())
        normal.assert_called_once()
        wake.assert_not_called()
    def test_wake_gate_bound_to_last_verified_usb(self):
        m=Mock(); m.connection_guard=None; m.wake_endpoint=ENDPOINT; m.wake_model="2K-FA"; m.retired=[]; m.feeds={}
        m.transport.get.return_value="USB / serial"; m.port.get.return_value="COM19"
        for model in ("1.3K-FA","1.5K-FA","2K-FA","1.5K-Taurus","1.0K-Taurus"):
            m.wake_model=model
            self.assertTrue(Monitor.can_wake(m))
        for model in ("1K-FA","1.0K-Taurus?",None):
            m.wake_model=model
            self.assertFalse(Monitor.can_wake(m))
        m.wake_model="2K-FA"
        for changed in ("COM20",""):
            m.port.get.return_value=changed
            self.assertFalse(Monitor.can_wake(m))
        m.port.get.return_value="COM19"; m.retired=[Mock()]
        self.assertFalse(Monitor.can_wake(m))
        m.retired=[]; m.feeds={"amp":{}}
        self.assertFalse(Monitor.can_wake(m))
        m.feeds={}; m.transport.get.return_value="SPE LAN-UNIT"
        self.assertFalse(Monitor.can_wake(m))
