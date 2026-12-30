"""Real loopback HTTP/TCP clients and the existing in-memory SPE device pair."""
import json
import queue
import socket
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from amp_connection import REQUEST, parse_status
from dual_amp import Station
from dual_demo import Bench
from remote_gateway import Gateway, private_address

def exact(sock,count):
    out=b""
    while len(out)<count:
        chunk=sock.recv(count-len(out))
        if not chunk:
            raise EOFError("Connection closed")
        out += chunk
    return out

class RemoteTests(unittest.TestCase):
    def setUp(self):
        self.bench=Bench(model="20K")
        self.station=Station(self.bench.open)
        self.gateway=Gateway(port=0,raw_peer="127.0.0.1",raw_ports=(0,0))
        self.hub=self.gateway.hub
        self.stop=threading.Event()
        self.paused=threading.Event()
        self.tasks=queue.Queue()
        self.worker=threading.Thread(target=self.owner,daemon=True)
        self.worker.start()
        self.addCleanup(self.cleanup_station)
        self.wait(lambda: all(a is not None for a in (self.hub.read() or {}).get("amplifiers",{}).values())
                  and bool((self.hub.read() or {}).get("amplifiers")))

    def owner(self):
        for role,device in self.bench.devices.items():
            self.station.connect(role,device)
        while not self.stop.is_set():
            try:
                fn,done=self.tasks.get_nowait()
                fn()
                done.set()
            except queue.Empty:
                pass
            if not self.paused.is_set():
                self.station.pump()
                self.hub.tick(self.station,simulated=True)
            self.stop.wait(.015)
        self.gateway.close()
        self.station.shutdown()
        for link in self.station.closing.values():
            link.worker.join(1)

    def cleanup_station(self):
        self.stop.set()
        self.worker.join(5)
        self.assertFalse(self.worker.is_alive())

    def change(self,fn):
        done=threading.Event()
        self.tasks.put((fn,done))
        self.assertTrue(done.wait(2))

    def wait(self,condition,timeout=3):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            if condition():
                return
            time.sleep(.02)
        self.fail("Remote condition not reached")

    def get(self,path="api/v1/status",body=None,token=True):
        headers={}
        if token:
            headers["Authorization"]="Bearer "+self.hub.token
        data=None
        if body is not None:
            data=json.dumps(body).encode("utf-8")
            headers["Content-Type"]="application/json"
        req=Request(self.gateway.url+path,data=data,headers=headers)
        try:
            with urlopen(req,timeout=5) as r:
                return r.status,r.read()
        except HTTPError as exc:
            return exc.code,exc.read()

    def state(self):
        code,data=self.get()
        self.assertEqual(code,200,data)
        return json.loads(data)

    def send(self,role,action,revision=None):
        if revision is None:
            revision=self.state()["revision"]
        return self.get("api/v1/control",{"target":role,"action":action,"revision":revision})

    def arm(self,raw=False):
        self.change(lambda:self.hub.set_controls(True,raw))
        self.wait(lambda: bool((self.hub.read() or {}).get("allowed",{}).get("A")))

    def test_dashboard_token_and_two_valid_streams(self):
        self.assertEqual(self.get("",token=False)[0],200)
        self.assertIn(b"AmpSuite Remote",self.get("",token=False)[1])
        self.assertEqual(self.get(token=False)[0],401)
        state=self.state()
        self.assertTrue(state["simulation"])
        self.assertEqual(state["amplifiers"]["A"]["model"],"2K-FA")
        self.assertEqual(state["amplifiers"]["B"]["lower_heatsink"],"33")
        self.assertEqual(state["allowed"],{})
        self.assertEqual(self.send("A","power")[0],409)
        self.assertFalse(self.bench.ports["A"].keys)
        self.change(lambda:setattr(self.bench,"case","TX sample"))
        def both_tx():
            amps=(self.hub.read() or {}).get("amplifiers",{})
            return ((amps.get("A") or {}).get("watts")=="1850"
                    and (amps.get("B") or {}).get("watts")=="1820")
        self.wait(both_tx)
        self.assertEqual(self.state()["amplifiers"]["B"]["watts"],"1820")

    def test_control_confirmed_and_replay_rejected(self):
        self.arm()
        rev=self.state()["revision"]
        self.assertEqual(self.send("B","power",rev)[0],200)
        self.assertEqual(self.state()["amplifiers"]["B"]["level"],"M")
        self.assertEqual(self.state()["amplifiers"]["A"]["level"],"L")
        self.assertEqual(self.send("B","power",rev)[0],409)
        self.assertEqual(self.bench.ports["B"].keys,[0x0B])
        self.assertEqual(self.send("B","tune")[0],400)

    def test_raw_spe_status_and_isolated_control(self):
        self.arm(raw=True)
        for role in ("A","B"):
            with socket.create_connection(self.gateway.raw_addresses[role],timeout=2) as sock:
                sock.settimeout(4)
                sock.sendall(REQUEST[:2])
                sock.sendall(REQUEST[2:])
                self.assertEqual(parse_status(exact(sock,75))[0],"2K-FA")
                if role=="B":
                    sock.sendall(bytes.fromhex("55 55 55 01 0B 0B"))
                    self.assertEqual(exact(sock,6),bytes.fromhex("AA AA AA 01 0B 0B"))
                    sock.sendall(REQUEST)
                    self.assertEqual(parse_status(exact(sock,75))[5],"M")
        self.assertEqual(self.bench.ports["A"].keys,[])
        self.assertEqual(self.bench.ports["B"].keys,[0x0B])

    def test_raw_refuses_unauthorized_and_unsupported_keys(self):
        with socket.create_connection(self.gateway.raw_addresses["A"],timeout=2) as sock:
            sock.sendall(REQUEST)
            self.assertEqual(parse_status(exact(sock,75))[0],"2K-FA")
            sock.sendall(bytes.fromhex("55 55 55 01 0D 0D"))
            self.assertEqual(sock.recv(6),b"")
        self.arm(raw=True)
        for payload in ("55 55 55 01 09 09","55 55 55 01 0B 0C","55 55 55 01 0A 0A"):
            with socket.create_connection(self.gateway.raw_addresses["A"],timeout=2) as sock:
                sock.sendall(bytes.fromhex(payload))
                self.assertEqual(sock.recv(6),b"")
        self.assertFalse(self.bench.ports["A"].keys)

    def test_remote_paired_monitor_only_and_tx_blocks(self):
        self.arm(raw=True)
        self.change(lambda:setattr(self.station,"paired",True))
        self.wait(lambda:(self.hub.read() or {}).get("paired"))
        self.assertEqual(self.send("AB","operate")[0],409)
        self.assertEqual(self.send("A","power")[0],409)
        self.assertEqual(self.state()["raw_allowed"],{})
        self.change(lambda:setattr(self.station,"paired",False))
        self.change(lambda:setattr(self.bench,"case","TX sample"))
        self.wait(lambda:(self.hub.read() or {}).get("amplifiers",{}).get("A",{}).get("rx_tx")=="TX")
        self.assertEqual(self.send("A","operate")[0],409)
        self.assertFalse(self.bench.ports["A"].keys)

    def test_stalled_owner_cannot_serve_stale_status_or_control(self):
        self.arm(raw=True)
        self.paused.set()
        self.wait(lambda:self.hub.read() is None)
        self.assertEqual(self.get()[0],503)
        with socket.create_connection(self.gateway.raw_addresses["A"],timeout=2) as sock:
            sock.sendall(REQUEST)
            self.assertEqual(sock.recv(6),b"")
        self.assertFalse(self.bench.ports["A"].keys)

    def test_private_bind_guards_and_raw_peer(self):
        for value in ("0.0.0.0","8.8.8.8","::","224.1.1.1"):
            with self.assertRaises(ValueError):
                private_address(value)
        other=Gateway(port=0,raw_peer="127.0.0.2",raw_ports=(0,0))
        try:
            with socket.create_connection(other.raw_addresses["A"],timeout=2) as sock:
                try:
                    sock.sendall(REQUEST)
                    self.assertEqual(sock.recv(80),b"")
                except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
                    # Windows may abort an intentionally rejected connection.
                    # An actual reply or timeout is still a test failure.
                    pass
        finally:
            other.close()

    def test_revocation_before_dispatch_never_sends_key(self):
        self.arm()
        revision=self.state()["revision"]
        self.paused.set()
        result=[]
        client=threading.Thread(target=lambda:result.append(self.send("A","operate",revision)),daemon=True)
        client.start()
        self.wait(lambda:not self.hub.requests.empty())
        self.change(lambda:self.hub.set_controls(False))
        self.paused.clear()
        client.join(4)
        self.assertEqual(result[0][0],409)
        self.assertFalse(self.bench.ports["A"].keys)

    def test_76_byte_wire_reply_preserved(self):
        unit=self.bench.ports["A"]
        orig=unit.status
        self.change(lambda:setattr(unit,"status",lambda:orig()[:-2]+b",\r\n"))
        self.wait(lambda:len(self.hub.raw_status("A") or b"")==76)
        with socket.create_connection(self.gateway.raw_addresses["A"],timeout=2) as sock:
            sock.sendall(REQUEST)
            packet=exact(sock,76)
            self.assertEqual(packet[-3:],b",\r\n")
            self.assertEqual(parse_status(packet)[0],"2K-FA")

    def test_marcus_repeated_polls_with_76_byte_reply(self):
        # Real iOS connection log: 55 55 55 01 90 90 0D 0A,
        # followed by a 76-byte 2K-FA status, at roughly 500 ms intervals.
        unit=self.bench.ports["A"]
        orig=unit.status
        self.change(lambda:setattr(unit,"status",lambda:orig()[:-2]+b",\r\n"))
        self.wait(lambda:len(self.hub.raw_status("A") or b"")==76)
        with socket.create_connection(self.gateway.raw_addresses["A"],timeout=2) as sock:
            for n in range(6):
                sock.sendall(bytes.fromhex("55 55 55 01 90 90 0D 0A"))
                packet=exact(sock,76)
                self.assertEqual(packet[-3:],b",\r\n")
                self.assertEqual(parse_status(packet)[0],"2K-FA")
                if n<5:
                    time.sleep(.5)
        self.assertFalse(unit.keys)

    def test_raw_mixed_poll_framing_and_split_terminator(self):
        for role in ("A","B"):
            with socket.create_connection(self.gateway.raw_addresses[role],timeout=2) as sock:
                # Coalesced writes, unframed and CRLF-terminated packets.
                sock.sendall(REQUEST+b"\r\n"+REQUEST+REQUEST+b"\r")
                for _ in range(3):
                    self.assertEqual(parse_status(exact(sock,75))[0],"2K-FA")
                # No need to wait for LF before replying to the six-byte poll.
                sock.sendall(b"\n"+REQUEST[:3])
                sock.sendall(REQUEST[3:]+b"\r")
                self.assertEqual(parse_status(exact(sock,75))[0],"2K-FA")
                sock.sendall(b"\n"+REQUEST)
                self.assertEqual(parse_status(exact(sock,75))[0],"2K-FA")
        self.assertFalse(self.bench.ports["A"].keys)
        self.assertFalse(self.bench.ports["B"].keys)

    def test_terminated_raw_control_guard_and_ack(self):
        key=bytes.fromhex("55 55 55 01 0B 0B")
        with socket.create_connection(self.gateway.raw_addresses["A"],timeout=2) as sock:
            sock.sendall(REQUEST+b"\r\n")
            self.assertEqual(parse_status(exact(sock,75))[0],"2K-FA")
            sock.sendall(key+b"\r\n")
            try:
                self.assertEqual(sock.recv(6),b"")
            except (ConnectionResetError,ConnectionAbortedError):
                pass
        self.assertFalse(self.bench.ports["A"].keys)
        self.arm(raw=True)
        with socket.create_connection(self.gateway.raw_addresses["B"],timeout=2) as sock:
            sock.sendall(REQUEST+b"\r\n")
            self.assertEqual(parse_status(exact(sock,75))[0],"2K-FA")
            sock.sendall(key+b"\r\n")
            self.assertEqual(exact(sock,6),bytes.fromhex("AA AA AA 01 0B 0B"))
            sock.sendall(REQUEST+b"\r\n")
            self.assertEqual(parse_status(exact(sock,75))[5],"M")
        self.assertFalse(self.bench.ports["A"].keys)
        self.assertEqual(self.bench.ports["B"].keys,[0x0B])

    def test_raw_rejects_invalid_separators_and_unknown_commands(self):
        self.arm(raw=True)
        for bad in (b"\n"+REQUEST,b"\rX"+REQUEST,b"\r\n\r\n"+REQUEST,
                    b"\r\n"+bytes.fromhex("55 55 55 01 80 80")):
            with socket.create_connection(self.gateway.raw_addresses["A"],timeout=2) as sock:
                sock.sendall(REQUEST)
                self.assertEqual(parse_status(exact(sock,75))[0],"2K-FA")
                sock.sendall(bad)
                try:
                    self.assertEqual(sock.recv(6),b"")
                except (ConnectionResetError,ConnectionAbortedError):
                    pass
        self.assertFalse(self.bench.ports["A"].keys)
