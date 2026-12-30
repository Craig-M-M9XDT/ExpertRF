import json
import socket
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from amp_connection import REQUEST, parse_status, read_status
from dual_amp import Device
from dual_demo import Bench, SimPort
from headless_station import HeadlessStation
from remote_gateway import Gateway
from station_discovery import Advertisement, choose_bind
from station_recovery import KnownAmp, Recovery
from test_remote_gateway import exact


class PowerPort(SimPort):
    def __init__(self,role,bench):
        super().__init__(role,bench)
        self.on=True

    def write(self,data):
        if data==REQUEST and not self.on:
            self.buffer=b""
            return len(data)
        result=super().write(data)
        if data==bytes.fromhex("55 55 55 01 0A 0A"):
            self.on=False
        return result


class OwnerTests(unittest.TestCase):
    def setUp(self):
        self.bench=Bench(model="20K")
        self.ports={r:PowerPort(r,self.bench) for r in ("A","B")}
        self.bench.ports=self.ports
        self.inventory=[Device("COM5","unique-a","SPE USB",1027,24577),
                        Device("COM7","unique-b","SPE USB",1027,24577)]
        self.known={r:KnownAmp.from_device(d,"2K-FA") for r,d in zip(("A","B"),self.inventory)}
        self.opened=[]
        self.wakes=[]
        def opener(endpoint):
            d=next((d for d in self.inventory if d.port==endpoint.address),None)
            if d is None: raise OSError("USB removed")
            role=next(r for r,k in self.known.items() if k.usb_id==d.usb_id)
            self.opened.append((role,endpoint.address))
            p=self.ports[role]
            p.closed=False
            return p
        def waker(endpoint,stop,history,expected_model,opener):
            self.wakes.append(endpoint.address)
            p=opener(endpoint)
            p.on=True
            return p,read_status(p,history)
        self.station=HeadlessStation(self.known,scanner=lambda:list(self.inventory),
                                     opener=opener,waker=waker,allow=True)
        self.gateway=Gateway(port=0,raw_peer="127.0.0.1",raw_ports=(0,0))
        self.gateway.hub.lifecycle_enabled=True  # local internal owner authorization; HTTP still requires HTTPS account
        self.hub=self.gateway.hub
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.gateway.close()
        self.station.close()

    def wait(self,condition,timeout=6):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            self.station.cycle(self.hub)
            if condition(): return
            time.sleep(.025)
        self.fail("Station condition not reached")

    def submit(self,role,action,revision=None):
        if revision is None: revision=self.hub.read()["revision"]
        result=[]
        t=threading.Thread(target=lambda:result.append(self.hub.submit(role,action,revision,lifecycle=True)),daemon=True)
        t.start()
        self.wait(lambda:bool(result))
        t.join(1)
        return result[0][0]

    def test_dual_detection_disconnect_renumber_and_raw(self):
        self.wait(lambda:len(self.station.current())==2)
        self.assertEqual(self.wakes,[])
        self.assertEqual(self.ports["A"].keys,[])
        with socket.create_connection(self.gateway.raw_addresses["A"],timeout=2) as sock:
            # Owner runs in this test thread, snapshot is already validated.
            sock.sendall(REQUEST+b"\r\n")
            self.assertEqual(parse_status(exact(sock,75))[0],"2K-FA")
        self.inventory.pop(0)
        self.station.disconnect("A","USB removed")
        self.wait(lambda:not self.station.busy("A") and not self.station.recovery["A"].device)
        self.assertIn("B",self.station.current())
        self.assertIsNotNone(self.hub.read())
        self.inventory.append(Device("COM19","unique-a","SPE USB",1027,24577))
        self.wait(lambda:"A" in self.station.current())
        self.assertIn(("A","COM19"),self.opened)
        self.assertFalse(self.wakes)
        self.assertFalse(self.ports["A"].keys)

    def test_authenticated_lifecycle_owner_power_off_and_explicit_wake(self):
        self.wait(lambda:len(self.station.current())==2 and
                  "power_off" in self.hub.read()["lifecycle"]["A"]["actions"])
        rev=self.hub.read()["revision"]
        self.assertEqual(self.submit("A","power_off",rev),202)
        self.wait(lambda:self.station.recovery["A"].action is None and not self.station.busy("A"))
        self.assertEqual(self.ports["A"].keys,[0x0A])
        self.assertFalse(self.ports["A"].on)
        self.assertTrue(self.station.recovery["A"].suspended)
        self.assertEqual(self.submit("A","power_off",rev),409)
        self.assertFalse(self.wakes)
        self.assertEqual(self.submit("A","power_on"),202)
        self.wait(lambda:"A" in self.station.current() and self.station.recovery["A"].action is None)
        self.assertEqual(self.wakes,["COM5"])
        self.assertEqual(self.ports["A"].keys,[0x0A])
        self.assertEqual(self.ports["B"].keys,[])

    def test_tx_and_duplicate_identity_block_control(self):
        self.wait(lambda:len(self.station.current())==2)
        self.bench.case="TX sample"
        self.wait(lambda:self.station.current().get("A",("","",""))[2]=="TX")
        self.assertNotIn("power_off",self.hub.read()["lifecycle"]["A"]["actions"])
        self.assertEqual(self.submit("A","power_off"),409)
        self.inventory.append(Device("COM6","unique-a","Other",1027,24577))
        rec=self.station.recovery["A"]
        rec.refresh_device(force=True)
        self.assertFalse(rec.actions())
        self.assertFalse(self.wakes)
        self.assertFalse(self.ports["A"].keys)

    def test_token_only_http_power_is_rejected(self):
        self.wait(lambda:len(self.station.current())==2)
        body=json.dumps({"target":"A","action":"power_off","revision":self.hub.read()["revision"]}).encode()
        req=Request(self.gateway.url+"api/v1/lifecycle",data=body,
            headers={"Authorization":"Bearer "+self.hub.token,"Content-Type":"application/json"})
        with self.assertRaises(HTTPError) as error: urlopen(req,timeout=3)
        self.assertEqual(error.exception.code,403)
        self.assertFalse(self.ports["A"].keys)


class RecoveryUnitTests(unittest.TestCase):
    def test_never_wake_when_silent_auto_retry(self):
        d=Device("COM1","id","SPE",1027,24577)
        now=[100.]
        b=Mock()
        b.current.return_value=None
        b.busy.return_value=False
        r=Recovery(b,KnownAmp.from_device(d,"2K-FA"),scanner=lambda:[d],allow=True,clock=lambda:now[0])
        r.tick()
        b.connect.assert_called_once_with(d,None)
        r.tick()
        now[0]+=3
        r.tick()
        self.assertEqual(b.connect.call_count,2)
        self.assertTrue(all(c.args[1] is None for c in b.connect.call_args_list))
        r.suspend()
        r.tick()
        now[0]+=40
        r.tick()
        self.assertEqual(b.connect.call_count,2)

    def test_saved_enrollment_validation(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"amp-a.json"
            known=KnownAmp("1027:24577:usb-serial","2K-FA")
            known.save(path)
            self.assertEqual(KnownAmp.load(path),known)
            with self.assertRaises(ValueError): KnownAmp("None:None:usb","2K-FA")
            with self.assertRaises(ValueError): KnownAmp("1027:24577:usb","Unknown")

    def test_private_route_selection_and_advertisement(self):
        run=Mock(return_value='[{"prefsrc":"192.168.3.61"}]')
        self.assertEqual(choose_bind("192.168.3.218",run=run),"192.168.3.61")
        run.assert_called_once()
        z=Mock()
        ad=Advertisement("192.168.3.61",8787,https=True,raw_ports={"A":4001},
                         name="test",zeroconf_module=z)
        self.assertEqual(z.Zeroconf.call_args.kwargs["interfaces"],["192.168.3.61"])
        props=z.ServiceInfo.call_args.kwargs["properties"]
        self.assertEqual(props,{"address":"192.168.3.61","scheme":"https","api":"1",
                                "spe_a":"4001","spe_b":"0"})
        ad.close()
        with self.assertRaises(ValueError):
            Advertisement("8.8.8.8",8787,https=True,raw_ports={},zeroconf_module=z)


class TaurusEnrollmentTests(unittest.TestCase):
    def test_taurus_enrolment_and_no_unsupervised_wake(self):
        usb = Device("COM10", "TEST", vid=1027, pid=24577)
        for model in ("1.0K-Taurus", "1.5K-Taurus"):
            known = KnownAmp.from_device(usb, model)
            worker = Mock()
            worker.current.return_value = None
            worker.busy.return_value = False
            owner = Recovery(worker, known, scanner=lambda: [usb], allow=True)
            self.assertEqual(owner.actions(), ["connect"])
            with self.assertRaises(ValueError):
                owner.start("power_on")
            worker.connect.assert_not_called()
        for model in ("1.0K-Taurus?", "1K-FA"):
            with self.assertRaises(ValueError):
                KnownAmp.from_device(usb, model)
