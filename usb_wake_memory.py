"""Remember only an actual checksum-validated USB session with unique USB identity."""
import json
from pathlib import Path
import tempfile
from amp_connection import USB_WAKE_MODELS, Endpoint
from dual_amp import devices, match_usb, port_identity
from platform_ui import appearance_path

class WakeMemory:
    def __init__(self, path=None, scanner=devices):
        self.path=Path(path or appearance_path().with_name("live-usb-wake.json"))
        self.scanner=scanner
        self.identity=self.model=None
        try:
            value=json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(value,dict) and isinstance(value.get("usb_id"),str) and value.get("model") in USB_WAKE_MODELS:
                self.identity,self.model=value["usb_id"],value["model"]
        except (OSError,ValueError,TypeError):
            pass

    def remember(self,endpoint,model):
        if endpoint.transport!="USB" or model not in USB_WAKE_MODELS:
            return
        inventory=self.scanner()
        matches=[d for d in inventory if port_identity(d.port)==port_identity(endpoint.address)]
        if len(matches)!=1:
            return
        d=matches[0]
        if not d.serial or not d.vid or not d.pid or not match_usb(d.usb_id,inventory):
            return
        if (self.identity,self.model)==(d.usb_id,model):
            return
        self.path.parent.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=self.path.parent,delete=False) as f:
                temp=Path(f.name)
                json.dump({"usb_id":d.usb_id,"model":model},f)
            temp.replace(self.path)
            self.identity,self.model=d.usb_id,model
        finally:
            if temp: temp.unlink(missing_ok=True)

    def resolve(self):
        if not self.identity or self.model not in USB_WAKE_MODELS:
            return None
        d=match_usb(self.identity,self.scanner())
        return Endpoint("USB",d.port) if d else None

    def clear(self):
        self.identity=self.model=None
        self.path.unlink(missing_ok=True)
