"""Explicit local browser permission bound to one enrolled USB identity."""
from dataclasses import dataclass
import json
from pathlib import Path
import tempfile
from station_recovery import KnownAmp

@dataclass(frozen=True)
class BrowserGrant:
    known: KnownAmp
    menu: bool = False
    raw_peer: str = ""

    def __post_init__(self):
        from remote_gateway import private_address
        if type(self.menu) is not bool or not isinstance(self.raw_peer,str) or (self.raw_peer and private_address(self.raw_peer)!=self.raw_peer):
            raise ValueError("Invalid saved control permission")

    @classmethod
    def load(cls,path):
        try:
            obj=json.loads(Path(path).read_text(encoding="utf-8"))
            if type(obj["menu"]) is not bool:
                raise ValueError("Invalid menu permission")
            return cls(KnownAmp(obj["usb_id"],obj["model"]),obj["menu"],obj.get("raw_peer",""))
        except (OSError,ValueError,TypeError,KeyError):
            return None

    def save(self,path):
        p=Path(path)
        p.parent.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=p.parent,
                    prefix=".browser-grant-",delete=False) as f:
                temp=Path(f.name)
                json.dump({"usb_id":self.known.usb_id,"model":self.known.model,"menu":self.menu,"raw_peer":self.raw_peer},f)
            temp.replace(p)
        finally:
            if temp is not None: temp.unlink(missing_ok=True)
