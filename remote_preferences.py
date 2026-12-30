"""Local connection preferences only; never save live permissions or tokens."""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import tempfile

from platform_ui import appearance_path
from remote_gateway import HTTP_PORT, SPE_PORTS, private_address


def preferences_path(single):
    return appearance_path().with_name("remote-single.json" if single else "remote-dual.json")


def valid_port(value):
    if type(value) is int:
        port = value
    elif isinstance(value,str) and value.strip().isascii() and value.strip().isdigit():
        port = int(value.strip())
    else:
        raise ValueError("Enter a TCP port from 1024 to 65535")
    if not 1024 <= port <= 65535:
        raise ValueError("Enter a TCP port from 1024 to 65535")
    return port


@dataclass(frozen=True)
class RemoteSettings:
    host: str = "127.0.0.1"
    http_port: int = HTTP_PORT
    peer: str = ""
    amp_a_port: int = SPE_PORTS[0]
    amp_b_port: int = SPE_PORTS[1]
    auto_serve: bool = False
    auto_reconnect: bool = False
    allow_recovery: bool = False

    @classmethod
    def validated(cls, host, http_port, peer, amp_a_port, amp_b_port, auto_serve=False, auto_reconnect=False, allow_recovery=False, *, single=False):
        if not isinstance(host,str) or not isinstance(peer,str):
            raise ValueError("Enter a valid local or VPN IPv4 address")
        host = private_address(host)
        peer = private_address(peer) if peer.strip() else ""
        ports = tuple(map(valid_port,(http_port,amp_a_port,amp_b_port)))
        active = ports[:2] if single else ports
        if len(set(active)) != len(active):
            raise ValueError("Choose distinct browser and amplifier TCP ports")
        if any(type(v) is not bool for v in (auto_serve,auto_reconnect,allow_recovery)):
            raise ValueError("Invalid recovery settings")
        return cls(host,ports[0],peer,ports[1],ports[2],auto_serve and single,auto_reconnect and single,allow_recovery and single)

    def raw_ports(self, single):
        return (self.amp_a_port,) if single else (self.amp_a_port,self.amp_b_port)


def load_settings(single, path=None):
    try:
        obj = json.loads(Path(path or preferences_path(single)).read_text(encoding="utf-8"))
        # Explicit allowlist: file contents cannot enable listening or controls.
        return RemoteSettings.validated(*(obj[k] for k in
            ("host","http_port","peer","amp_a_port","amp_b_port")),
            *(obj.get(k,False) for k in ("auto_serve","auto_reconnect","allow_recovery")),single=single)
    except (ValueError, TypeError, KeyError, OSError, OverflowError):
        return RemoteSettings()


def save_settings(settings, single, path=None):
    settings = RemoteSettings.validated(**asdict(settings),single=single)
    path = Path(path or preferences_path(single))
    path.parent.mkdir(parents=True,exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,
                                         prefix=".remote-",delete=False) as handle:
            temp = Path(handle.name)
            json.dump(asdict(settings),handle,indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
