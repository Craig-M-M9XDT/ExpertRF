"""Opt-in private-network AmpSuite gateway; the station owner remains the only writer.

Network threads never touch serial ports, Tk or Station. They consume immutable
published snapshots and submit bounded, expiring requests to the owning thread.
"""
from dataclasses import dataclass, field
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
import ipaddress
import json
import queue
import secrets
import socket
import socketserver
import threading
import time

from amp_connection import COMMANDS, REQUEST, LOCAL_NETWORKS
from dual_amp import AMPS, DUAL_MODELS, MAX_AGE, paired_fields, pair_summary
from remote_auth import PasswordLogin
from meter_scales import display_status, power_face, remote_ranges
from remote_digest import DigestAccount, DigestLogin
from station_recovery import RECOVERY_ACTIONS

HTTP_PORT = 8787
SPE_PORTS = (4001, 4002)
ACTIONS = ("standby", "operate", "power", "input", "antenna", "display", "light_on", "light_off")
BROWSER_MENU_ACTIONS = ("cat","left","right","set")
RAW_CODES = {COMMANDS[a]: a for a in ACTIONS if a not in ("standby", "operate")}
KEY_PREFIX = b"\x55\x55\x55\x01"
MAX_PUBLISH_AGE = .7
MAX_WAIT = 3.5
FIELDS = ("model", "mode", "rx_tx", "band", "watts", "level", "input", "antenna",
          "bank", "atu", "atu_swr", "antenna_swr", "voltage", "current",
          "heatsink", "warning_alarm", "lower_heatsink", "internal_combiner", "rx_antenna")


def private_address(value):
    # Reject wildcard, public and multicast addresses, including IPv4-mapped IPv6.
    a = ipaddress.IPv4Address(value.strip())
    if not any(a in n for n in LOCAL_NETWORKS):
        raise ValueError("Use a specific local or VPN IPv4 address, not a public or wildcard address")
    return str(a)


@dataclass
class Ticket:
    target: str
    action: str
    revision: int
    raw: bool
    lifecycle: bool = False
    expires: float = field(default_factory=lambda: time.monotonic()+MAX_WAIT)
    done: threading.Event = field(default_factory=threading.Event)
    result: tuple = (503, "Request expired")
    cancelled: threading.Event = field(default_factory=threading.Event)

    session_valid: Callable[[], bool] | None = field(default=None, repr=False)

    def revoked(self):
        return self.session_valid is not None and not self.session_valid()

    def finish(self, code, message):
        self.result = (code, message)
        self.done.set()


class RemoteHub:
    """One owner thread calls tick/set_controls/close. Clients only read/submit."""
    def __init__(self, token=None):
        self.token = token or secrets.token_urlsafe(24)
        self.lock = threading.Lock()
        self.requests = queue.Queue(4)
        self.closed = threading.Event()
        self.control = False
        self.raw_control = False
        self.lifecycle_enabled = False
        self.revision = 0
        self.signature = None
        self.published = None
        self.raw_frames = {}
        self.pending = None

    def set_controls(self, enabled, raw=False):
        self.control, self.raw_control = bool(enabled), bool(enabled and raw)
        self.signature = None
        self.revision += 1
        # Invalidate cached permission immediately, including during a Tk modal dialog.
        with self.lock:
            self.published = None
            self.raw_frames = {}
        if self.pending and (not enabled or (self.pending[0].raw and not self.raw_control)):
            self.pending[1].abort()

    def read(self):
        with self.lock:
            record = self.published
        if (self.closed.is_set() or not record
                or time.monotonic()-record[0] > MAX_PUBLISH_AGE):
            return None
        return record[1]

    def raw_status(self, role):
        with self.lock:
            item = self.raw_frames.get(role)
            stamp = self.published[0] if self.published else 0
        now = time.monotonic()
        if (self.closed.is_set() or not item or now-stamp > MAX_PUBLISH_AGE
                or now-item[0] > MAX_AGE):
            return None
        return item[1]

    def submit(self, target, action, revision, *, raw=False, lifecycle=False, session_valid=None):
        if (target not in (*AMPS, "AB") or action not in (RECOVERY_ACTIONS if lifecycle else ACTIONS if raw else (*ACTIONS,*BROWSER_MENU_ACTIONS))
                or type(revision) is not int or (lifecycle and (raw or target not in AMPS))):
            return 400, "Invalid target, action or revision"
        if self.closed.is_set() or self.read() is None:
            return 503, "Station unavailable"
        ticket = Ticket(target, action, revision, raw, lifecycle, session_valid=session_valid)
        try:
            self.requests.put_nowait(ticket)
        except queue.Full:
            return 429, "Remote request queue busy"
        if not ticket.done.wait(MAX_WAIT):
            ticket.cancelled.set()
            return 504, "Outcome unconfirmed; inspect amplifier before retrying"
        return ticket.result

    def _controls(self, station, states, raw=False):
        # Until physically tested, paired network operation is monitor-only
        # apart from requesting standby for both via the authenticated API.
        if not self.control or (raw and not self.raw_control):
            return {}
        if station.paired:
            if not raw and station.enabled("AB", "standby", states):
                return {"AB": ["standby"]}
            return {}
        actions=(*ACTIONS,*BROWSER_MENU_ACTIONS) if not raw and getattr(station,"menu_enabled",False) else ACTIONS
        return {role: [a for a in actions if station.enabled(role, a, states)]
                for role in AMPS}

    def tick(self, station, simulated=False):
        if self.closed.is_set():
            return
        now = time.monotonic()
        completion = None
        if self.pending:
            ticket, op, owner = self.pending
            disconnected = owner is not station or any(
                station.links.get(r) is not link for r,link in op.links.items())
            if (ticket.revoked() or ticket.cancelled.is_set() or disconnected or now >= ticket.expires
                    or op.cancelled.is_set() or not self.control
                    or (ticket.raw and not self.raw_control)
                    or (ticket.action in BROWSER_MENU_ACTIONS and not getattr(station,"menu_enabled",False))):
                op.abort()
                completion = (ticket, 409, "Outcome unconfirmed or cancelled; inspect amplifier")
                self.pending = None
            elif len(op.outcomes) == len(op.links):
                ok = all(result[0] for result in op.outcomes.values())
                completion = (ticket, 200 if ok else 409,
                              "Confirmed" if ok else getattr(op,"note","Unconfirmed; inspect amplifier"))
                self.pending = None

        states = station.current(now)
        recovery=getattr(station,"recovery",{})
        lifecycle={role:owner.snapshot() for role,owner in recovery.items()}
        lifecycle_busy=any(owner.action for owner in recovery.values())
        for item in lifecycle.values():
            if not self.lifecycle_enabled or self.pending or lifecycle_busy:
                item["actions"]=[]
        controls = self._controls(station, states) if not self.pending and not lifecycle_busy else {}
        raw_controls = self._controls(station, states, True) if not self.pending and not lifecycle_busy else {}
        lcd=getattr(station,"browser_lcd",lambda:{})()
        menu_signature=tuple((r,tuple(v["lines"]),tuple(v["highlights"]),v["set"],v["tune"]) for r,v in lcd.items() if getattr(station,"menu_enabled",False))
        sig = (id(station), station.paired, bool(simulated), self.control, self.raw_control,
               tuple((r, id(station.links[r]), paired_fields(s)) for r,s in states.items()),
               tuple((r, tuple(a)) for r,a in controls.items()),
               tuple((r, tuple(a)) for r,a in raw_controls.items()),menu_signature,
               tuple((r,tuple(a["actions"]),a["usb_present"],a["connected"],a["busy"])
                     for r,a in lifecycle.items()))
        if sig != self.signature:
            self.revision += 1
            self.signature = sig
        raw = {}
        amps = {}
        for r in AMPS:
            s = states.get(r)
            if not s:
                amps[r] = None
                continue
            link = station.links[r]
            # The history capture must correspond to the published, validated
            # sample (never a failed or future capture).
            cap = link.sample.capture
            if (cap and cap.status == s[:16] and cap.monotonic <= link.sample.stamp
                    and now-cap.monotonic <= MAX_AGE and s[0] in DUAL_MODELS):
                raw[r] = (cap.monotonic, cap.frame)
            displayed = display_status(s, cap, link.sample.stamp)
            amps[r] = dict(zip(FIELDS, displayed))
            appearance = getattr(getattr(station, "monitor", None), "appearance", None)
            drive_scale = getattr(appearance, "standby_scale", getattr(station, "standby_scale", "Auto"))
            face = power_face(s, drive_scale)
            ranges, unit = remote_ranges(s[0], getattr(appearance, "temp_scale", "As reported"))
            amps[r].update(level_label=face.level, rf_scale_w=face.watts, rf_drive=face.drive,
                           meter_ranges=ranges, temperature_unit=unit)
            amps[r]["age_ms"] = round(max(0, now-link.sample.stamp)*1000)
        total = delta = None
        pair_note = "Independent mode"
        if station.paired:
            pair_note,total,delta = pair_summary(states.get("A"), states.get("B"))
            if total is not None and abs(station.links["A"].sample.stamp-station.links["B"].sample.stamp)>.6:
                total=delta=None
        single = bool(getattr(station, "single", False))
        supported = not single or ("A" in states and states["A"][0] in DUAL_MODELS)
        note = ("Enable Allow remote control in AmpSuite on the station computer"
                if supported and not self.control else getattr(station, "control_reason", lambda: "")())
        data = {"api": 1, "revision": self.revision, "simulation": bool(simulated),
                "paired": station.paired, "single": single, "control_enabled": self.control and supported,
                "amplifiers": amps, "allowed": controls, "raw_allowed": raw_controls,
                "lifecycle":lifecycle,"lcd":lcd,"lcd_supported":hasattr(station,"browser_lcd"),"menu_enabled":bool(getattr(station,"menu_enabled",False)),
                "control_note":note,
                "pair": {"note": pair_note, "reported_sum_w": total, "difference_w": delta}}
        with self.lock:
            self.published = (now, data)
            self.raw_frames = raw
        if completion:
            ticket,code,note = completion
            ticket.finish(code,note)

        # One active operation. No automatic retries, even on timeout or lost ACK.
        if self.pending:
            return
        try:
            ticket = self.requests.get_nowait()
        except queue.Empty:
            return
        # Sign-out or expiry may have happened while the request waited for
        # the station owner. Check both ordinary keys and lifecycle operations.
        if ticket.revoked():
            ticket.finish(401, "Session ended before dispatch")
            return
        permit = ({r:v["actions"] for r,v in lifecycle.items()} if ticket.lifecycle else
                  raw_controls if ticket.raw else controls)
        if (ticket.cancelled.is_set() or now >= ticket.expires or
                ticket.revision != self.revision or ticket.action not in permit.get(ticket.target, ())):
            ticket.finish(409, "State changed, control disabled or command unavailable")
            return
        if ticket.lifecycle:
            try:
                recovery[ticket.target].start(ticket.action)
            except (ValueError,OSError) as exc:
                ticket.finish(409,str(exc))
                return
            self.revision+=1
            self.signature=None
            with self.lock:
                self.published=None
                self.raw_frames={}
            ticket.finish(202,"Request accepted • monitor station status; never repeat an uncertain power command")
            return
        try:
            op = station.issue(ticket.target, ticket.action, expires=ticket.expires)
        except ValueError as exc:
            ticket.finish(409, str(exc))
            return
        self.pending = (ticket, op, station)
        self.revision += 1
        self.signature = None
        # A consumed revision cannot authorize a second request.
        with self.lock:
            self.published = None
            self.raw_frames = {}

    def close(self):
        self.closed.set()
        self.lifecycle_enabled=False
        self.set_controls(False)
        if self.pending:
            ticket,_,_ = self.pending
            ticket.finish(503, "Remote access stopped; inspect amplifier")
            self.pending = None
        while True:
            try:
                self.requests.get_nowait().finish(503, "Remote access stopped")
            except queue.Empty:
                break


class BoundedServer(socketserver.ThreadingMixIn):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = False

    def __init__(self, *args, **kw):
        self.slots = threading.BoundedSemaphore(12)
        super().__init__(*args, **kw)

    def verify_request(self, request, address):
        try:
            private_address(address[0])
        except ValueError:
            return False
        return getattr(self, "peer", None) in (None, address[0])

    def process_request(self, request, address):
        if not self.slots.acquire(False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request,address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request,address)
        finally:
            self.slots.release()


class APIHTTP(BoundedServer, HTTPServer):
    tls_context = None
    login = None

    def finish_request(self, request, client_address):
        if self.tls_context is None:
            return super().finish_request(request,client_address)
        # Handshake inside the bounded client worker, not the accept loop.
        request.settimeout(3)
        try:
            with self.tls_context.wrap_socket(request,server_side=True) as secured:
                super().finish_request(secured,client_address)
        except OSError:
            return


class APIHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def setup(self):
        self.request.settimeout(3)
        super().setup()

    def log_message(self, *args):
        pass  # Do not log URLs, credentials or private station telemetry.

    def send_body(self, code, body, kind="application/json", *, challenge=None):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        if challenge:
            self.send_header("WWW-Authenticate",challenge)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def result(self, code, obj):
        self.send_body(code, json.dumps(obj, separators=(",", ":")).encode("utf-8"))

    def authorized(self):
        supplied = self.headers.get("Authorization", "")
        if self.server.login:
            valid = supplied.startswith("Bearer ") and self.server.login.authorized(
                self.client_address[0],supplied[7:])
        else:
            expected = "Bearer " + self.server.hub.token
            try:
                valid = secrets.compare_digest(supplied, expected)
            except TypeError:
                valid = False
        if not valid:
            self.result(401, {"error": "Access token required"})
        return valid

    def do_GET(self):
        if self.path == "/":
            from remote_dashboard import HTML
            if isinstance(self.server.login,DigestLogin):
                login=self.server.login
                peer=self.client_address[0]
                token=login.signin(peer,self.headers.get("Authorization",""),"GET","/")
                if not token:
                    challenge=login.challenge(peer)
                    self.send_body(401 if challenge else 429,b"Sign in to AmpSuite. Trusted LAN or encrypted VPN only.",
                                   "text/plain; charset=utf-8",challenge=challenge)
                    return
                page=HTML.replace('let token=""', 'let token='+json.dumps(token),1)
                self.send_body(200,page.encode("utf-8"),"text/html; charset=utf-8")
            else:
                self.send_body(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/v1/auth/mode":
            mode={"password":bool(self.server.login)}
            if isinstance(self.server.login,DigestLogin):
                mode["digest"]=True
            self.result(200,mode)
        elif self.path == "/api/v1/status":
            if self.authorized():
                data = self.server.hub.read()
                self.result(200 if data else 503, data or {"error": "Station unavailable"})
        else:
            self.result(404, {"error": "Not found"})

    def auth_post(self):
        login=self.server.login
        if not login or self.server.hub.closed.is_set():
            self.result(403,{"error":"Password login unavailable"})
            return
        peer=self.client_address[0]
        if self.path=="/api/v1/auth/logout":
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<=n<=1024:
                    raise ValueError()
                if n:
                    self.rfile.read(n)
            except (ValueError,OSError):
                self.result(400,{"error":"Invalid logout"})
                return
            token=self.headers.get("Authorization","")
            if token.startswith("Bearer "):
                login.logout(peer,token[7:])
            self.result(200,{"result":"Disconnected"})
            return
        if isinstance(login,DigestLogin):
            self.result(403,{"error":"Open the dashboard and use the browser username/password prompt"})
            return
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=1024 or self.headers.get_content_type()!="application/json":
                raise ValueError()
            obj=json.loads(self.rfile.read(n))
            if not isinstance(obj,dict):
                raise ValueError()
            if self.path=="/api/v1/auth/start" and set(obj)=={"username","nonce"}:
                result=login.begin(peer,obj["username"],obj["nonce"])
            elif self.path=="/api/v1/auth/finish" and set(obj)=={"nonce","proof"}:
                result=login.finish(peer,obj["nonce"],obj["proof"])
            else:
                raise ValueError()
        except (ValueError,TypeError,UnicodeError,OSError):
            self.result(401,{"error":"Login failed or expired; check credentials or wait"})
            return
        self.result(200,result)

    def do_POST(self):
        if self.path in ("/api/v1/auth/start","/api/v1/auth/finish","/api/v1/auth/logout"):
            self.auth_post()
            return
        lifecycle=self.path=="/api/v1/lifecycle"
        if self.path != "/api/v1/control" and not lifecycle:
            self.result(404, {"error": "Not found"})
            return
        if not self.authorized():
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 512 or self.headers.get_content_type() != "application/json":
                raise ValueError()
            obj = json.loads(self.rfile.read(n))
            if not isinstance(obj,dict) or set(obj) != {"target","action","revision"}:
                raise ValueError()
            if not isinstance(obj["target"],str) or not isinstance(obj["action"],str):
                raise ValueError()
        except (ValueError, UnicodeError, OSError):
            self.result(400, {"error": "Invalid control request"})
            return
        if lifecycle and (not self.server.login or not self.server.hub.lifecycle_enabled):
            self.result(403,{"error":"Station recovery requires username/password login and local authorization"})
            return
        current = None
        login = self.server.login
        if login:
            # Capture only login state, never the HTTP handler or connection.
            peer = self.client_address[0]
            token = self.headers.get("Authorization", "")[7:]
            def current():
                return login.authorized(peer, token)
        code,note = self.server.hub.submit(obj["target"],obj["action"],obj["revision"],
                                           lifecycle=lifecycle, session_valid=current)
        self.result(code, {"result": note})


class RawTCP(BoundedServer, socketserver.TCPServer):
    pass


class RawHandler(socketserver.BaseRequestHandler):
    """Recognise just complete SPE status / ordinary key frames, never proxy bytes."""
    def handle(self):
        self.request.settimeout(3)
        hub = self.server.hub
        role = self.server.role
        buf = bytearray()
        may_have_terminator = False
        try:
            while not hub.closed.is_set():
                chunk = self.request.recv(6-len(buf))
                if not chunk:
                    return
                buf.extend(chunk)
                # Native binary clients send six bytes; SmartSDR also appends
                # CRLF. TCP can split or combine either form. Reply immediately
                # to the six-byte frame and consume at most one exact CRLF at
                # the next frame boundary, never scan past arbitrary bytes.
                if may_have_terminator:
                    if buf[0] == 0x0D:
                        if len(buf) < 2:
                            continue
                        if buf[1] != 0x0A:
                            return
                        del buf[:2]
                    may_have_terminator = False
                if len(buf)<6:
                    continue
                frame = bytes(buf)
                buf.clear()
                may_have_terminator = True
                if frame == REQUEST:
                    status = hub.raw_status(role)
                    if status is None:
                        return
                    self.request.sendall(status)
                    continue
                if frame[:4] != KEY_PREFIX or frame[4] != frame[5]:
                    return
                data = hub.read()
                if not data or not data["amplifiers"].get(role):
                    return
                if frame[4] == COMMANDS["operate"]:
                    action = "standby" if data["amplifiers"][role]["mode"]=="Operate" else "operate"
                else:
                    action = RAW_CODES.get(frame[4])
                if not action or action not in data["raw_allowed"].get(role, ()):
                    return
                code,_ = hub.submit(role, action, data["revision"], raw=True)
                if code != 200 or hub.closed.is_set():
                    return
                # Only acknowledge after the real station worker got an ACK
                # and confirmed its requested status. Never invent a success.
                self.request.sendall(b"\xaa\xaa\xaa\x01"+frame[4:])
        except (OSError, TimeoutError):
            return


class Gateway:
    """A stopped gateway is discarded; start a new one with a new access token."""
    def __init__(self, host="127.0.0.1", port=HTTP_PORT, raw_peer=None, raw_ports=SPE_PORTS, *, roles=AMPS, account=None, lifecycle=False):
        host = private_address(host)
        peer = private_address(raw_peer) if raw_peer else None
        if not isinstance(port,int) or not 0 <= port <= 65535:
            raise ValueError("Invalid HTTP port")
        self.hub = RemoteHub()
        self.hub.lifecycle_enabled=bool(account and lifecycle)
        self.servers = []
        self.threads = []
        self.login = (DigestLogin(account) if isinstance(account,DigestAccount) else PasswordLogin(account)) if account else None
        try:
            tls = account.tls_context() if account else None
            server = APIHTTP((host,port), APIHandler)
            server.hub = self.hub
            server.tls_context,server.login=tls,self.login
            self.servers.append(server)
            self.url = f"{'https' if tls else 'http'}://{host}:{server.server_address[1]}/"
            self.raw_addresses = {}
            self.raw_peer=peer
            if peer:
                for role,p in zip(roles,raw_ports):
                    raw = RawTCP((host,p),RawHandler)
                    raw.hub,raw.peer,raw.role = self.hub,peer,role
                    self.servers.append(raw)
                    self.raw_addresses[role] = raw.server_address
            for server in self.servers:
                worker = threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},
                                          name="AmpSuite remote listener",daemon=True)
                worker.start()
                self.threads.append(worker)
        except BaseException:
            self.close()
            raise

    def close(self):
        self.hub.close()
        if self.login:
            self.login.close()
        for server in self.servers[:len(self.threads)]:
            server.shutdown()
        for server in self.servers:
            server.server_close()
        self.servers.clear()
        self.threads.clear()
