"""Private IPv4 selection and DNS-SD advertisement (no telemetry or secrets)."""
import ipaddress
import json
import socket
import subprocess

from remote_gateway import private_address


def private_nonloop(value):
    address=private_address(value)
    if ipaddress.IPv4Address(address).is_loopback:
        raise ValueError("No usable LAN/VPN IPv4 address")
    return address


def choose_bind(peer=None,*,run=subprocess.check_output):
    """For Pi choose the route to the approved peer, or the default LAN route.
    No outbound packets are sent by 'ip route get'.
    """
    def query(command):
        try:
            return json.loads(run(command,text=True,timeout=2))
        except subprocess.SubprocessError as exc:
            raise ValueError("Network interface discovery unavailable") from exc
    if peer:
        target=private_nonloop(peer)
        out=query(["ip","-j","-4","route","get",target])
        if out and out[0].get("prefsrc"):
            return private_nonloop(out[0]["prefsrc"])
    routes=query(["ip","-j","-4","route","show","default"])
    routes=sorted((r for r in routes if r.get("dev")),key=lambda r:r.get("metric",0))
    command=["ip","-j","-4","addr","show","scope","global"]
    if routes: command.extend(("dev",routes[0]["dev"]))
    interfaces=query(command)
    candidates=[]
    for interface in interfaces:
        for item in interface.get("addr_info",[]):
            try: addr=private_nonloop(item.get("local",""))
            except ValueError: continue
            if addr not in candidates: candidates.append(addr)
    if len(candidates)!=1:
        raise ValueError("No unique private IPv4 address; set --bind to the station LAN/VPN address")
    return candidates[0]


class Advertisement:
    """Advertise only the active specifically bound interface, not all adapters."""
    def __init__(self,host,port,*,https,raw_ports,name=None,zeroconf_module=None):
        host=private_nonloop(host)
        if zeroconf_module is None:
            import zeroconf as zeroconf_module
        z=zeroconf_module
        label=name or socket.gethostname().split(".")[0]
        label="".join(c for c in label if c.isascii() and (c.isalnum() or c in "-_"))[:40] or "station"
        service_type="_ampsuite._tcp.local."
        props={"address":host,"scheme":"https" if https else "http","api":"1",
               "spe_a":str(raw_ports.get("A",0)),"spe_b":str(raw_ports.get("B",0))}
        self.info=z.ServiceInfo(service_type,f"AmpSuite-{label}.{service_type}",
            addresses=[socket.inet_aton(host)],port=port,properties=props,
            server=f"{label}.local.")
        self.zc=z.Zeroconf(interfaces=[host],ip_version=z.IPVersion.V4Only)
        try:
            self.zc.register_service(self.info,allow_name_change=True)
        except BaseException:
            self.zc.close()
            raise

    def close(self):
        try: self.zc.unregister_service(self.info)
        finally: self.zc.close()
