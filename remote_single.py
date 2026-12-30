"""Remote adapter for the existing Live amplifier worker.

Implements the narrow Station interface consumed by RemoteHub. Only the Tk
owner reads the monitor's mutable state. The worker owns the physical port and
executes a single-amplifier fresh-status operation.
"""
from dataclasses import dataclass
from pathlib import Path
import queue
import threading
import time
from dual_amp import Snapshot, MAX_AGE, DUAL_MODELS, dual_control_allowed, paired_fields, devices, match_usb, port_identity
from remote_gateway import ACTIONS
from remote_panel import RemotePanel
from remote_preferences import load_settings, preferences_path
from station_recovery import KnownAmp, Recovery
from amp_connection import Endpoint, open_endpoint, read_status, read_lcd, control_allowed, _press_once, MENU_KEYS
from browser_grant import BrowserGrant



MENU_ACTIONS=tuple(MENU_KEYS)

def live_control_allowed(action,status):
    """Use existing Live rules, not paired-amplifier interlocks."""
    if not status or status[0] not in DUAL_MODELS:
        return False
    if action=="power_off":
        return dual_control_allowed(action,status)
    return action in (*ACTIONS,*MENU_ACTIONS) and control_allowed(action,status[:16])

class LiveOperation:
    """Exactly one worker/one confirmed key; no dual policy or retries."""
    def __init__(self,link,action,status,expires=None,screen=None):
        self.links={"A":link}
        self.action,self.expected,self.screen=action,paired_fields(status),screen
        self.expires=min(time.monotonic()+2.5,expires) if expires is not None else time.monotonic()+2.5
        self.cancelled=threading.Event()
        self.outcomes={}
        self.note="Unconfirmed; inspect amplifier"
    def abort(self):
        self.cancelled.set()
    def perform(self,role,port):
        link=self.links[role]
        action=self.action
        # For a page-sensitive key, validate the physical screen just before
        # the fresh RF/status preflight. Never send a blind menu key.
        if action in MENU_ACTIONS:
            try: screen=read_lcd(port)
            except ValueError: screen=None
            if screen is None or screen!=self.screen or screen.tune_lit:
                before=read_status(port,link.history,extended=True)
                return before,"LCD changed or unavailable • no key sent",False
        before=read_status(port,link.history,extended=True)
        if (self.cancelled.is_set() or link.stop.is_set() or time.monotonic()>=self.expires
                or paired_fields(before)!=self.expected or not live_control_allowed(action,before)):
            return before,"State changed • no key sent",False
        _press_once(port,action)
        if action=="power_off":
            return None,"Power off acknowledged",True
        after=read_status(port,link.history,extended=True)
        if after[0]!=before[0]:
            raise ValueError("Amplifier identity changed after key")
        if action in ("operate","standby"):
            ok=after[1].lower()==action
            return after,after[1]+" confirmed" if ok else "Mode unconfirmed",ok
        index={"antenna":7,"power":5,"input":6}.get(action)
        ok=index is None or before[index]!=after[index]
        return after,"Key acknowledged" if ok else "Key acknowledged; setting unchanged",ok

@dataclass
class LiveLink:
    feed: dict
    model: str
    history: object
    sample: Snapshot | None = None

    @property
    def stop(self):
        return self.feed["stop"]


class SingleStation:
    single = True
    paired = False

    def __init__(self, monitor):
        self.monitor = monitor
        self.links = {}
        self.recovery = {}
        self.menu_enabled=False

    def sync(self):
        m = self.monitor
        feed = m.feeds.get("amp")
        status = m.latest
        # The original 1K-FA has a different protocol/meaning of fields.
        # Do not advertise it as a modern SPE remote device.
        if (not feed or not m.endpoint or m.endpoint.transport not in ("USB", "LAN")
                or not feed.get("established") or not feed["thread"].is_alive()
                or not status or not m.status_history or not feed.get("stamp")):
            self.links.clear()
            return
        link = self.links.get("A")
        if (not link or link.feed is not feed or link.model != status[0]
                or link.history is not m.status_history):
            link = self.links["A"] = LiveLink(feed, status[0], m.status_history)
        stamp = feed["stamp"]
        if link.sample is None or link.sample.stamp != stamp or link.sample.status != status:
            cap = link.history.capture_at(stamp,status)
            link.sample = Snapshot(stamp,status,cap)

    def current(self, now=None):
        now = time.monotonic() if now is None else now
        link = self.links.get("A")
        if (link and link.sample and self.monitor.feeds.get("amp") is link.feed
                and link.feed["thread"].is_alive() and not link.stop.is_set()
                and now-link.sample.stamp <= MAX_AGE):
            return {"A":link.sample.status}
        return {}

    def lcd(self):
        link=self.links.get("A")
        record=link.feed.get("lcd") if link and self.monitor.feeds.get("amp") is link.feed else None
        if record and time.monotonic()-record[0]<=1.2 and self.current():
            return record[1]
        return None

    def browser_lcd(self):
        screen=self.lcd()
        return {"A":{"lines":screen.lines,"highlights":screen.highlights,
                     "set":screen.set_lit,"tune":screen.tune_lit}} if screen else {}

    def control_reason(self):
        status = self.current().get("A")
        if not status: return "Waiting for fresh amplifier status"
        if status[0] not in DUAL_MODELS:
            return "Monitor only • remote keys are unavailable for this model"
        if self.monitor.menu is not None: return "Close the local Amp menu to use browser keys"
        if self.monitor.pending: return "A key is already pending"
        if self.monitor.tune_lit: return "TUNE active • keys paused"
        if status[2]!="RX": return "Return to RX to use controls"
        if status[0]=="1.0K-Taurus":
            return "1.0K Taurus • Display and authorised LCD keys in Standby/RX only"
        return ""

    def enabled(self, target, action, current=None):
        m = self.monitor
        states = self.current() if current is None else current
        link = self.links.get("A")
        return bool(target == "A" and action in (*ACTIONS,*MENU_ACTIONS,"power_off") and link
                    and m.feeds.get("amp") is link.feed and not m.pending
                    and m.menu is None and not m.tune_lit
                    and (action not in MENU_ACTIONS or (self.menu_enabled and self.lcd() is not None))
                    and live_control_allowed(action,states.get("A")))

    def issue(self, target, action, *, expires=None):
        self.sync()
        states = self.current()
        if not self.enabled(target,action,states):
            raise ValueError("Live amplifier state changed or control unavailable")
        link = self.links["A"]
        op = LiveOperation(link,action,states["A"],expires,screen=self.lcd() if action in MENU_ACTIONS else None)
        try:
            # The existing worker recognises this special operation, rather
            # than bypassing its queue or opening another serial handle.
            link.feed["commands"].put_nowait(("remote",op.expires,op.cancelled,states["A"],op))
        except queue.Full as exc:
            op.abort()
            raise ValueError("Live amplifier worker busy") from exc
        self.monitor.pending = action
        self.monitor.control_note.configure(text="Remote request • checking fresh RX status…")
        self.monitor.refresh_controls()
        return op


class LiveRecoveryBackend:
    """Reuse Live amplifier's exclusive worker, not a second serial handle."""
    def __init__(self,station,known,scanner=devices):
        self.station,self.known,self.scanner=station,known,scanner
        self.monitor=station.monitor
        self.owned_feed=None

    def current(self):
        return self.station.current().get("A")

    def busy(self):
        return "amp" in self.monitor.feeds or bool(self.monitor.retired)

    def connect(self,device,wake_model=None):
        m=self.monitor
        if self.busy() or device.usb_id!=self.known.usb_id:
            raise ValueError("Another USB session owns the amplifier")
        endpoint=Endpoint("USB",device.port)
        def checked_open(_endpoint):
            current=match_usb(self.known.usb_id,self.scanner())
            if not current or port_identity(current.port)!=port_identity(device.port):
                raise ValueError("Enrolled USB amplifier is absent or moved")
            port=open_endpoint(endpoint)
            if wake_model:
                return port
            try:
                if read_status(port)[0]!=self.known.model:
                    raise ValueError("Unexpected amplifier model")
                return port
            except BaseException:
                port.close()
                raise
        m.transport.set("USB / serial")
        # Keep the existing GUI model/endpoint controls in sync.
        m.port.set(device.port)
        m.begin_connection(endpoint,wake_model=wake_model,endpoint_opener=checked_open)
        self.owned_feed=m.feeds.get("amp")
        if not self.owned_feed:
            raise ValueError("Connection blocked by station guard")

    def matches_current(self,device):
        endpoint=self.monitor.endpoint
        return bool(endpoint and endpoint.transport=="USB" and
                    port_identity(endpoint.address)==port_identity(device.port))

    def power_off(self):
        device=match_usb(self.known.usb_id,self.scanner())
        if not device or not self.matches_current(device):
            raise ValueError("Live USB identity changed")
        return self.station.issue("A","power_off")

    def stop(self):
        if self.owned_feed is not None and self.monitor.feeds.get("amp") is self.owned_feed:
            self.monitor.disconnected("Recovery connection stopped")


class SingleRemote:
    """RemotePanel host using the real single-monitor connection, no simulator."""
    bench = None

    def __init__(self, monitor):
        self.monitor = monitor
        self.page = monitor.panel
        self.remote_button = monitor.remote_button
        self.station = SingleStation(monitor)
        self.panel = RemotePanel(self)
        self.auto_start_pending=False
        self.retry_at=0.
        self.enrollment_path=preferences_path(True).with_name("live-enrolled-amp.json")
        self.grant_path=self.enrollment_path.with_name("live-browser-grant.json")
        self.grant=BrowserGrant.load(self.grant_path)
        self.grant_scan_at=0.
        self.grant_device=None
        self.grant_feed=None

    def remote_start_guard(self):
        guard = getattr(self.monitor,"remote_server_guard",None)
        return guard() if guard else ""

    def enroll_usb(self):
        self.station.sync()
        status=self.station.current().get("A")
        endpoint=self.monitor.endpoint
        if not status or not endpoint or endpoint.transport!="USB":
            raise ValueError("First connect the direct SPE USB amplifier and wait for verified status")
        inventory=devices()
        matches=[d for d in inventory if port_identity(d.port)==port_identity(endpoint.address)]
        if len(matches)!=1 or not matches[0].usb_id:
            raise ValueError("A stable unique USB serial number is required")
        if len([d for d in inventory if d.usb_id==matches[0].usb_id])!=1:
            raise ValueError("USB identity is ambiguous")
        KnownAmp.from_device(matches[0],status[0]).save(self.enrollment_path)

    def grant_matches(self,force=False):
        grant=self.grant
        if not grant: return False
        try:
            m=self.monitor
            state=self.station.current().get("A")
            feed=m.feeds.get("amp")
            if not state or state[0]!=grant.known.model or not m.endpoint or m.endpoint.transport!="USB":
                return False
            now=time.monotonic()
            if force or self.grant_feed is not feed or now>=self.grant_scan_at:
                self.grant_feed=feed
                self.grant_scan_at=now+1.
                self.grant_device=None
                if KnownAmp.load(self.enrollment_path)!=grant.known: return False
                self.grant_device=match_usb(grant.known.usb_id,devices())
            return bool(self.grant_device and port_identity(self.grant_device.port)==port_identity(m.endpoint.address))
        except (OSError,ImportError,ValueError):
            return False

    def save_browser_grant(self,menu=False):
        known=KnownAmp.load(self.enrollment_path)
        if not known: raise ValueError("Enroll the verified USB amplifier first")
        previous=self.grant
        self.grant=BrowserGrant(known,bool(menu),previous.raw_peer if previous and previous.known==known else "")
        try:
            if not self.grant_matches(force=True):
                raise ValueError("Connect the enrolled USB amplifier and wait for valid status")
            self.grant.save(self.grant_path)
        except Exception:
            self.grant=previous
            raise

    def save_raw_grant(self,peer):
        if not self.grant: raise ValueError("Remember browser control first")
        if peer and not self.grant_matches(force=True):
            raise ValueError("Connect the verified enrolled amplifier first")
        new=BrowserGrant(self.grant.known,self.grant.menu,peer)
        if not peer:
            self.grant=new  # fail closed for the running server even on disk error
        new.save(self.grant_path)
        self.grant=new

    def revoke_browser_grant(self):
        self.grant=None
        self.station.menu_enabled=False
        self.grant_path.unlink(missing_ok=True)

    def prepare_recovery(self,settings):
        self.station.recovery.clear()
        if not (settings.auto_reconnect or settings.allow_recovery):
            return
        known=KnownAmp.load(self.enrollment_path)
        if not known:
            raise ValueError("Enroll the current verified USB amplifier before enabling recovery")
        backend=LiveRecoveryBackend(self.station,known)
        rec=Recovery(backend,known,auto=settings.auto_reconnect,allow=settings.allow_recovery)
        # A running session for another port must never authorize this enrollment.
        if self.monitor.endpoint and self.monitor.endpoint.transport=="USB":
            current=match_usb(known.usb_id,devices())
            if not current or port_identity(current.port)!=port_identity(self.monitor.endpoint.address):
                rec.allow=False
                rec.suspend("Different local USB session • recovery disabled")
        elif self.monitor.endpoint:
            rec.allow=False
            rec.suspend("Non-USB local session • recovery disabled")
        self.station.recovery["A"]=rec

    def stop_recovery(self):
        for rec in self.station.recovery.values(): rec.close()
        self.station.recovery.clear()

    def suspend(self):
        for rec in self.station.recovery.values(): rec.suspend("Disconnected locally • auto reconnect paused")

    def on_disconnect(self,message):
        if message.startswith(("Power-off acknowledged","Power off acknowledged","Recovery connection stopped")):
            self.suspend()

    def resume_local(self,endpoint):
        for rec in self.station.recovery.values():
            device=rec.refresh_device(force=True)
            if endpoint.transport=="USB" and device and port_identity(endpoint.address)==port_identity(device.port):
                rec.resume()
            else:
                rec.allow=False
                rec.suspend("Different local connection • recovery disabled")

    def schedule_auto_start(self):
        if load_settings(True,self.panel.settings_path).auto_serve:
            self.auto_start_pending=True

    def show(self):
        self.station.sync()
        self.panel.show()

    def tick(self):
        self.station.sync()
        if self.auto_start_pending and not self.panel.gateway and time.monotonic()>=self.retry_at:
            self.retry_at=time.monotonic()+5
            self.panel.show(hidden=True)
            self.panel.start(quiet=True)
            if self.panel.gateway: self.auto_start_pending=False
        if self.panel.gateway:
            for rec in self.station.recovery.values():
                rec.tick(permit_auto=not self.panel.gateway.hub.pending)
        self.panel.tick()

    def stop(self):
        self.auto_start_pending=False
        self.panel.stop()
