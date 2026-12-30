"""Owner-thread connection recovery; ordinary retries never change power state."""
from dataclasses import dataclass
import json
from pathlib import Path
import tempfile
import time

from amp_connection import USB_WAKE_EXPERIMENTAL_MODELS
from dual_amp import DUAL_MODELS, dual_control_allowed, match_usb, devices

RECOVERY_ACTIONS=("connect","power_on","power_off")


@dataclass(frozen=True)
class KnownAmp:
    usb_id: str
    model: str

    def __post_init__(self):
        if not isinstance(self.usb_id,str) or len(self.usb_id)>300:
            raise ValueError("Invalid USB identity")
        fields=self.usb_id.split(":",2)
        if (len(fields)!=3 or not all(x.isdigit() and 0<int(x)<=65535 for x in fields[:2])
                or not fields[2] or self.model not in DUAL_MODELS):
            raise ValueError("A supported SPE model and unique USB VID/PID/serial are required")

    @classmethod
    def from_device(cls,device,model):
        return cls(device.usb_id,model)

    @classmethod
    def load(cls,path):
        try:
            obj=json.loads(Path(path).read_text(encoding="utf-8"))
            return cls(obj["usb_id"],obj["model"])
        except FileNotFoundError:
            return None
        except (ValueError,TypeError,KeyError) as exc:
            raise ValueError("Invalid enrolled amplifier identity") from exc

    def save(self,path):
        path=Path(path)
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,
                                             prefix=".amp-",delete=False) as f:
                temp=Path(f.name)
                json.dump({"usb_id":self.usb_id,"model":self.model},f)
            temp.replace(path)
        finally:
            if temp is not None: temp.unlink(missing_ok=True)


class Recovery:
    """Backend owns the physical handle. One known device, one lifecycle action.

    Backend implements current(), busy(), connect(device,wake_model=None),
    power_off(), stop(). Never interpret a silent port as powered off.
    """
    def __init__(self,backend,known,*,scanner=devices,auto=True,allow=False,clock=time.monotonic):
        self.backend,self.known,self.scanner=backend,known,scanner
        self.auto,self.allow,self.clock=auto,allow,clock
        self.device=None
        self.scan_due=self.next_try=0.
        self.delay=2.
        self.action=None
        self.deadline=0.
        self.op=None
        self.suspended=False
        self.note="Waiting for enrolled USB amplifier"

    def refresh_device(self,force=False):
        now=self.clock()
        if force or now>=self.scan_due:
            self.scan_due=now+1
            try: self.device=match_usb(self.known.usb_id,self.scanner())
            except (ImportError,OSError,ValueError): self.device=None
        return self.device

    def suspend(self,note="Connection paused locally"):
        self.suspended=True
        self.note=note

    def resume(self):
        self.suspended=False
        self.next_try=0.

    def close(self):
        self.allow=False
        self.suspended=True
        if self.op: self.op.abort()
        self.op=None
        if self.action in ("connect","power_on","auto_connect"):
            self.backend.stop()
        self.action=None

    def actions(self):
        if not self.allow or self.action or not self.refresh_device():
            return []
        current=self.backend.current()
        if current:
            matched=getattr(self.backend,"matches_current",lambda device:True)(self.device)
            return ["power_off"] if matched and current[0]==self.known.model and dual_control_allowed("power_off",current) else []
        if self.backend.busy():
            return []
        # Experimental Taurus USB wake requires local supervision.
        return ["connect"] if self.known.model in USB_WAKE_EXPERIMENTAL_MODELS else ["connect","power_on"]

    def snapshot(self):
        current=self.backend.current()
        return {"model":self.known.model,"usb_present":bool(self.device),
                "connected":bool(current and current[0]==self.known.model),
                "auto_reconnect":self.auto and not self.suspended,
                "busy":bool(self.action or self.backend.busy() and not current),
                "note":self.note,"actions":self.actions()}

    def start(self,action):
        if action not in RECOVERY_ACTIONS or action not in self.actions():
            raise ValueError("Station action unavailable; inspect equipment and permissions")
        if not self.refresh_device(force=True) or action not in self.actions():
            raise ValueError("Enrolled USB device unavailable, changed or ambiguous")
        self.action=action
        self.deadline=self.clock()+(27 if action=="power_on" else 5)
        try:
            if action=="power_off":
                self.suspended=True  # Never reconnect automatically after off/unknown off result.
                self.op=self.backend.power_off()
                self.note="Explicit power-off request • waiting for amplifier ACK"
            else:
                self.suspended=(action=="power_on")
                self.backend.connect(self.device,self.known.model if action=="power_on" else None)
                self.note="One USB wake requested • verifying" if action=="power_on" else "Connecting to enrolled USB amplifier"
        except Exception:
            self.action=None
            self.suspended=True
            self.note="Request could not start; inspect amplifier"
            raise

    def tick(self,*,permit_auto=True):
        now=self.clock()
        self.refresh_device()
        current=self.backend.current()
        if current and current[0]!=self.known.model:
            self.suspend("Unexpected amplifier model • recovery blocked")
            self.backend.stop()
            self.action=None
            return
        if self.action=="power_off":
            if self.op and self.op.outcomes:
                result=next(iter(self.op.outcomes.values()))
                self.note=("Power-off acknowledged • front-panel off not independently verified"
                           if result[0] else "Power-off unconfirmed • inspect amplifier")
                self.action=self.op=None
            elif now>=self.deadline or not self.backend.busy():
                if self.op: self.op.abort()
                self.note="Power-off outcome unconfirmed • inspect amplifier; command not retried"
                self.action=self.op=None
            return
        if self.action in ("connect","power_on","auto_connect"):
            if current:
                self.note="Fresh SPE status verified"
                self.action=None
                self.suspended=False
                self.delay=2.
            elif not self.backend.busy() or now>=self.deadline:
                if self.backend.busy(): self.backend.stop()
                wake=self.action=="power_on"
                self.action=None
                self.note=("USB wake unconfirmed • no second pulse" if wake
                           else "No verified status • power state unknown")
                self.next_try=now+self.delay
                self.delay=min(30.,self.delay*2)
                if wake: self.suspended=True
            return
        if current:
            if not self.suspended:
                self.note="Fresh SPE status verified"
            self.delay=2.
            return
        if not self.device and not self.suspended:
            self.note="Enrolled USB amplifier absent or ambiguous"
        if (permit_auto and self.auto and not self.suspended and self.device and
                now>=self.next_try and not self.backend.busy()):
            try:
                # Read-only connection (no wake pulse or key).
                self.backend.connect(self.device,None)
                self.action="auto_connect"
                self.deadline=now+5
                self.note="Reconnecting to enrolled USB amplifier"
            except (ValueError,OSError):
                self.next_try=now+self.delay
                self.delay=min(30.,self.delay*2)
                self.note="Connection unavailable • retry scheduled"
