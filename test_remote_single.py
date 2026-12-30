"""Single Live amplifier network gateway using its actual existing poll worker."""
import json
import queue
import socket
import threading
import time
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from amp_connection import Endpoint, REQUEST, parse_status, LCD
from dual_demo import Bench
from live_amp import Monitor
from remote_gateway import Gateway
from remote_single import SingleStation
from test_remote_gateway import exact

class LiveRemoteTests(TestCase):
    def setUp(self):
        self.bench=Bench(model="20K")
        self.port=self.bench.ports["A"]
        self.stop=threading.Event()
        self.tasks=queue.Queue()
        self.monitor=SimpleNamespace(feeds={},retired=[],endpoint=Endpoint("USB","COM19"),
            latest=None,status_history=None,pending=None,menu=None,tune_lit=False,
            control_note=Mock(),refresh_controls=Mock(),refresh_vendor_buttons=Mock(),
            wake_scan_at=0., restore_wake=Mock(), refresh_power_on=Mock(),
            samples=Mock(),temp_scale=Mock(),panel=Mock(),
            demo_due=None,legacy_streaming=lambda:False, tick=lambda:None)
        m=self.monitor
        m.temp_scale.get.return_value="°C"
        m.display=lambda data,error,stamp=None:setattr(m,"latest",data)
        m.disconnected=lambda reason:(Monitor.stop_feed(m,"amp"),setattr(m,"latest",None))
        self.station=SingleStation(m)
        self.gateway=Gateway(port=0,raw_peer="127.0.0.1",raw_ports=(0,),roles=("A",))
        self.hub=self.gateway.hub
        m.remote=SimpleNamespace(tick=self.update_remote)
        self.open=patch("live_amp.open_endpoint",return_value=self.port)
        self.lcd=patch("live_amp.read_lcd",return_value=None)
        self.open_mock=self.open.start()
        self.lcd_mock=self.lcd.start()
        self.addCleanup(self.lcd.stop)
        self.addCleanup(self.open.stop)
        self.owner_error = None
        self.thread=threading.Thread(target=self.owner,daemon=True)
        self.thread.start()
        self.addCleanup(self.cleanup_owner)
        self.wait(lambda:bool(self.station.current()))

    def update_remote(self):
        self.station.sync()
        self.hub.tick(self.station)

    def owner(self):
        m=self.monitor
        try:
            Monitor.start_feed(m,"amp",m.endpoint)
            while not self.stop.is_set():
                try:
                    fn,done = self.tasks.get_nowait()
                except queue.Empty:
                    pass
                else:
                    fn()
                    done.set()
                Monitor.tick(m)
                self.stop.wait(.015)
        except Exception as exc:
            self.owner_error = exc
        finally:
            self.gateway.close()
            Monitor.stop_feed(m,"amp")
            for worker in m.retired:
                worker.join(2)

    def cleanup_owner(self):
        self.stop.set()
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())
        if self.owner_error is not None:
            raise self.owner_error

    def change(self,fn):
        done=threading.Event()
        self.tasks.put((fn,done))
        self.assertTrue(done.wait(2))

    def wait(self,fn,timeout=3):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            if fn():
                return
            time.sleep(.02)
        self.fail("Live amplifier remote condition not reached")

    def request(self,path="api/v1/status",payload=None):
        req=Request(self.gateway.url+path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Authorization":"Bearer "+self.hub.token,"Content-Type":"application/json"})
        try:
            with urlopen(req,timeout=5) as r:
                return r.status,json.loads(r.read())
        except HTTPError as exc:
            return exc.code,json.loads(exc.read())

    def state(self):
        code,state=self.request()
        self.assertEqual(code,200,state)
        return state

    def arm(self):
        self.change(lambda:self.hub.set_controls(True,True))
        self.wait(lambda:"power" in (self.hub.read() or {}).get("allowed",{}).get("A",()))

    def test_standby_display_preference_is_visible_without_any_remote_permission(self):
        for setting,limit in (("100 W",100),("200 W",200),("Auto",200)):
            self.change(lambda: setattr(self.monitor,"appearance",SimpleNamespace(standby_scale=setting)))
            self.wait(lambda: (self.hub.read()["amplifiers"]["A"] or {}).get("rf_scale_w")==limit)
            self.assertEqual(self.state()["amplifiers"]["A"]["rf_scale_w"],limit)
            self.assertFalse(self.hub.control)
            self.assertFalse(self.port.keys)

    def test_taurus_browser_and_tcp_use_one_control_gate(self):
        for wire,model in (("15T","1.5K-Taurus"),("10T","1.0K-Taurus")):
            self.change(lambda: self.hub.set_controls(False))
            self.change(lambda: setattr(self.bench,"model",wire))
            self.wait(lambda: (self.hub.read()["amplifiers"]["A"] or {}).get("model")==model)
            self.assertFalse(self.state()["allowed"])
            self.change(lambda: self.hub.set_controls(True,True))
            self.wait(lambda: "display" in self.hub.read()["allowed"].get("A",()))
            state=self.state()
            self.assertEqual("input" in state["allowed"]["A"],wire=="15T")
            if wire=="10T":
                code,_=self.request("api/v1/control",{"target":"A","action":"operate","revision":state["revision"]})
                self.assertNotEqual(code,200)
            code,_=self.request("api/v1/control",{"target":"A","action":"display","revision":self.state()["revision"]})
            self.assertEqual(code,200)
            with socket.create_connection(self.gateway.raw_addresses["A"],timeout=4) as sock:
                sock.sendall(REQUEST)
                self.assertEqual(parse_status(exact(sock,75))[0],model)
                sock.sendall(bytes.fromhex("55 55 55 01 0C 0C"))
                self.assertEqual(exact(sock,6),bytes.fromhex("AA AA AA 01 0C 0C"))
        self.assertEqual(self.port.keys,[12]*4)

    def test_taurus_command_limits(self):
        from remote_single import live_control_allowed
        from test_status_frame_matrix import fixture
        from dual_amp import allowed
        for wire in ("10T","15T"):
            s=parse_status(fixture(wire,True))
            self.assertFalse(allowed("AB","operate",{"A":s,"B":s},True))
            self.assertTrue(live_control_allowed("set",s))
            tx=s[:2]+("TX",)+s[3:]
            self.assertFalse(live_control_allowed("display",tx))
            self.assertEqual(live_control_allowed("operate",s),wire=="15T")
            for model in ("1K-FA","1.0K-Taurus?"):
                self.assertFalse(live_control_allowed("display",(model,)+s[1:]))

    def test_native_live_session_is_single_and_reuses_one_worker(self):
        state=self.state()
        self.assertTrue(state["single"])
        self.assertEqual(state["amplifiers"]["A"]["model"],"2K-FA")
        amp = state["amplifiers"]["A"]
        self.assertEqual(amp["meter_ranges"]["current"],[0,80])
        self.assertEqual(amp["meter_ranges"]["atu_swr"],[1,3])
        self.assertEqual(amp["meter_ranges"]["antenna_swr"],[1,5])
        self.assertEqual(amp["rf_scale_w"],200)
        self.assertTrue(amp["rf_drive"])
        self.assertEqual((amp["heatsink"],amp["lower_heatsink"],amp["internal_combiner"]),("32","31","30"))
        self.assertIsNone(state["amplifiers"]["B"])
        self.assertEqual(set(self.gateway.raw_addresses),{"A"})
        self.arm()
        state=self.state()
        code,_=self.request("api/v1/control",{"target":"A","action":"power","revision":state["revision"]})
        self.assertEqual(code,200)
        self.assertEqual(self.state()["amplifiers"]["A"]["level"],"M")
        self.assertEqual(self.port.keys,[0x0B])
        self.assertEqual(len(self.monitor.latest),16)
        self.open_mock.assert_called_once_with(self.monitor.endpoint)

    def test_live_raw_tcp_returns_captured_status_and_confirmed_key(self):
        self.arm()
        with socket.create_connection(self.gateway.raw_addresses["A"],timeout=2) as sock:
            sock.settimeout(4)
            sock.sendall(REQUEST)
            self.assertEqual(parse_status(exact(sock,75))[0],"2K-FA")
            sock.sendall(bytes.fromhex("55 55 55 01 0B 0B"))
            self.assertEqual(exact(sock,6),bytes.fromhex("AA AA AA 01 0B 0B"))
            sock.sendall(REQUEST)
            self.assertEqual(parse_status(exact(sock,75))[5],"M")
        self.open_mock.assert_called_once()

    def test_local_menu_or_pending_key_blocks_remote(self):
        self.arm()
        self.change(lambda:setattr(self.monitor,"pending","display"))
        self.wait(lambda:not (self.hub.read() or {}).get("allowed",{}).get("A"))
        state=self.state()
        self.assertEqual(self.request("api/v1/control",{"target":"A","action":"power","revision":state["revision"]})[0],409)
        self.assertFalse(self.port.keys)

    def test_legacy_transport_does_not_publish_modern_data(self):
        self.change(lambda:setattr(self.monitor,"endpoint",Endpoint("LEGACY","COM19")))
        self.wait(lambda:(self.hub.read() or {}).get("amplifiers",{}).get("A") is None)
        self.assertIsNone(self.state()["amplifiers"]["A"])
        self.assertIsNone(self.hub.raw_status("A"))
    
    def test_disconnect_stops_remote_commands_and_status(self):
        self.arm()
        self.change(lambda:Monitor.stop_feed(self.monitor,"amp"))
        self.wait(lambda:(self.hub.read() or {}).get("amplifiers",{}).get("A") is None)
        state=self.state()
        self.assertEqual(self.request("api/v1/control",{"target":"A","action":"operate","revision":state["revision"]})[0],409)
        self.assertIsNone(self.hub.raw_status("A"))
        # Wait for the retired feed to leave the monitor. An event loop which
        # died on its first idle tick must not count as a clean disconnect.
        self.wait(lambda: self.monitor.restore_wake.called)
        self.change(lambda: None)
        self.assertTrue(self.thread.is_alive())
        self.assertFalse(self.port.keys)

    def test_marcus_operate_and_input_with_swr_warning_76_byte_frames(self):
        original=self.port.status
        def warning_status():
            raw=original()
            data=raw[4:-4].replace(b",N,N,",b",S,N,")
            return raw[:4]+data+sum(data).to_bytes(2,"little")+b",\r\n"
        self.change(lambda:setattr(self.port,"status",warning_status))
        self.wait(lambda:len(self.hub.raw_status("A") or b"")==76)
        self.arm()
        with socket.create_connection(self.gateway.raw_addresses["A"],timeout=2) as sock:
            sock.settimeout(4)
            sock.sendall(REQUEST+b"\r\n")
            self.assertEqual(parse_status(exact(sock,76))[-1],"S / N")
            sock.sendall(bytes.fromhex("55 55 55 01 0D 0D 0D 0A"))
            self.assertEqual(exact(sock,6),bytes.fromhex("AA AA AA 01 0D 0D"))
            sock.sendall(REQUEST+b"\r\n")
            self.assertEqual(parse_status(exact(sock,76))[1],"Operate")
            sock.sendall(bytes.fromhex("55 55 55 01 01 01 0D 0A"))
            self.assertEqual(exact(sock,6),bytes.fromhex("AA AA AA 01 01 01"))
            sock.sendall(REQUEST+b"\r\n")
            self.assertEqual(parse_status(exact(sock,76))[6],"2")
        self.assertEqual(self.port.keys,[0x0D,0x01])
        self.open_mock.assert_called_once()

    def test_browser_lcd_requires_fresh_frame_and_separate_permission(self):
        screen=LCD(tuple(["SET".ljust(40)]+[" ".ljust(40)]*7),((0,0,3),),False,True)
        self.lcd_mock.return_value=screen
        self.arm()
        self.wait(lambda:bool((self.hub.read() or {}).get("lcd")))
        self.assertNotIn("set",self.state()["allowed"]["A"])
        self.change(lambda:setattr(self.station,"menu_enabled",True))
        self.wait(lambda:"set" in (self.hub.read() or {}).get("allowed",{}).get("A",()))
        state=self.state()
        self.assertEqual(state["lcd"]["A"]["lines"][0].strip(),"SET")
        self.assertNotIn("set",state["raw_allowed"]["A"])
        with patch("remote_single.read_lcd",return_value=screen):
            code,_=self.request("api/v1/control",{"target":"A","action":"set","revision":state["revision"]})
        self.assertEqual(code,200)
        self.assertEqual(self.port.keys,[0x11])
        self.wait(lambda:"set" in (self.hub.read() or {}).get("allowed",{}).get("A",()))
        state=self.state()
        other=LCD(tuple(["OTHER".ljust(40)]+[" ".ljust(40)]*7),(),False,True)
        with patch("remote_single.read_lcd",return_value=other):
            code,_=self.request("api/v1/control",{"target":"A","action":"left","revision":state["revision"]})
        self.assertEqual(code,409)
        self.assertEqual(self.port.keys,[0x11])

    def test_marcus_timed_polls_on_single_live_worker(self):
        orig=self.port.status
        self.change(lambda:setattr(self.port,"status",lambda:orig()[:-2]+b",\r\n"))
        self.wait(lambda:len(self.hub.raw_status("A") or b"")==76)
        with socket.create_connection(self.gateway.raw_addresses["A"],timeout=2) as sock:
            for n in range(4):
                sock.sendall(bytes.fromhex("55 55 55 01 90 90 0D 0A"))
                packet=exact(sock,76)
                self.assertEqual(parse_status(packet)[0],"2K-FA")
                self.assertEqual(packet[-3:],b",\r\n")
                if n<3:
                    time.sleep(.5)
        self.assertFalse(self.port.keys)
        self.open_mock.assert_called_once()
