#!/usr/bin/env python3
"""ExpertRF Pi station service. No Tk, no desktop, no firmware tools."""
import argparse
import getpass
from pathlib import Path
import signal
import sys
import threading
import time

from amp_connection import Endpoint, open_endpoint, read_status
from dual_amp import devices, port_identity
from headless_station import HeadlessStation
from remote_auth import load_account, save_account
from remote_digest import DigestAccount
from remote_gateway import Gateway, private_address
from remote_preferences import valid_port
from station_discovery import Advertisement, choose_bind, private_nonloop
from station_recovery import KnownAmp


def known_path(directory,role): return directory/f"amp-{role.lower()}.json"


def enroll(directory,role,port):
    inventory=devices()
    matches=[d for d in inventory if port_identity(d.port)==port_identity(port)]
    if len(matches)!=1 or not matches[0].usb_id:
        raise ValueError("Select an actual direct SPE USB port with a stable unique serial number")
    device=matches[0]
    if sum(d.usb_id==device.usb_id for d in inventory)!=1:
        raise ValueError("USB serial is ambiguous")
    other=KnownAmp.load(known_path(directory,"B" if role=="A" else "A"))
    if other and other.usb_id==device.usb_id:
        raise ValueError("Device already assigned to the other amplifier")
    handle=open_endpoint(Endpoint("USB",device.port))
    try: model=read_status(handle)[0]
    finally: handle.close()
    known=KnownAmp.from_device(device,model)
    known.save(known_path(directory,role))
    print(f"Amp {role}: verified {model} and saved unique USB identity")


def configure_login(directory):
    username=input("Local username: ").strip()
    password=getpass.getpass("Local password (4–128 printable ASCII characters, prefer 15+): ")
    if password!=getpass.getpass("Confirm password: "):
        raise ValueError("Passphrases do not match")
    account=DigestAccount.create(username,password)
    save_account(account,directory/"remote-login.json")
    print("Saved local password verifier; no plaintext password stored. Trusted LAN or encrypted VPN only.")


def run(args,stop):
    directory=Path(args.config_dir).expanduser()
    known={r:k for r in ("A",) if (k:=KnownAmp.load(known_path(directory,r)))}
    if not known:
        raise ValueError("Enroll amplifier A before starting the single-amplifier server")
    account=load_account(directory/"remote-login.json")
    if not account and not sys.stdout.isatty():
        raise ValueError("Configure username/password login before starting a background service; no token is written to system logs")
    if (args.allow_power or args.allow_controls or args.allow_raw_control) and not account:
        raise ValueError("Remote control/power requires a locally configured username/password account")
    if args.allow_raw_control and (not args.allow_controls or not args.peer):
        raise ValueError("Raw control additionally requires --allow-controls and --peer")
    ports=tuple(valid_port(x) for x in (args.port,args.spe_a,args.spe_b))
    if len(set(ports))!=len(ports):
        raise ValueError("Choose distinct TCP ports")
    peer=private_nonloop(args.peer) if args.peer else None
    fixed=private_nonloop(args.bind) if args.bind!="auto" else None
    if account: account.tls_context()  # Invalid certificate cannot silently downgrade.
    station=HeadlessStation(known,allow=args.allow_power)
    scale = getattr(args, "standby_scale", "auto")
    station.standby_scale = "Auto" if scale == "auto" else scale + " W"
    gateway=ad=None
    next_check=0.
    last_error=""
    try:
        while not stop.is_set():
            now=time.monotonic()
            if now>=next_check:
                next_check=now+5
                try:
                    desired=fixed or choose_bind(peer)
                    if gateway and desired!=active_host:
                        if ad: ad.close(); ad=None
                        gateway.close(); gateway=None
                    if not gateway:
                        active_host=desired
                        gateway=Gateway(active_host,ports[0],peer,raw_ports=ports[1:],
                            roles=tuple(known),account=account,lifecycle=args.allow_power)
                        gateway.hub.set_controls(args.allow_controls,args.allow_raw_control)
                        print("ExpertRF station:",gateway.url,flush=True)
                        if not account:
                            print("Temporary monitor token (local console only):",gateway.hub.token,flush=True)
                        print("SPE TCP:",{r:a[1] for r,a in gateway.raw_addresses.items()},flush=True)
                        if not args.no_mdns:
                            try:
                                ad=Advertisement(active_host,ports[0],https=gateway.url.startswith("https:"),
                                      raw_ports={r:a[1] for r,a in gateway.raw_addresses.items()},name=args.name)
                            except Exception as exc:
                                print("mDNS unavailable; use printed station address:",exc,flush=True)
                        last_error=""
                except (OSError,ValueError) as exc:
                    if str(exc)!=last_error:
                        print("Waiting for private network:",exc,flush=True)
                        last_error=str(exc)
                    if gateway:
                        if ad: ad.close(); ad=None
                        gateway.close(); gateway=None
            station.cycle(gateway.hub if gateway else None)
            stop.wait(.025)
    finally:
        if ad: ad.close()
        if gateway: gateway.close()
        station.close()


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config-dir",default="~/.config/M9XDT/ampsuite-headless")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("list-usb",help="List serial candidates without opening ports")
    e=sub.add_parser("enroll",help="Explicitly verify an already powered direct SPE USB")
    e.add_argument("role",choices=("A",)); e.add_argument("port")
    e.add_argument("--confirm-direct-usb",action="store_true")
    sub.add_parser("configure-login")
    s=sub.add_parser("serve")
    s.add_argument("--bind",default="auto")
    s.add_argument("--peer",help="Optional trusted SmartSDR client's private IPv4")
    s.add_argument("--port",type=int,default=8787)
    s.add_argument("--spe-a",type=int,default=4001);s.add_argument("--spe-b",type=int,default=4002)
    s.add_argument("--name")
    s.add_argument("--no-mdns",action="store_true")
    s.add_argument("--standby-scale", choices=("auto","100","200"), default="auto",
                   help="Display the Standby drive meter in watts without changing amplifier settings")
    s.add_argument("--allow-power",action="store_true",help="Explicit locally authorized authenticated power/connection actions")
    s.add_argument("--allow-controls",action="store_true",help="Ordinary authenticated front-panel control")
    s.add_argument("--allow-raw-control",action="store_true",help="Additional raw SPE control for approved peer")
    args=p.parse_args(argv)
    try:
        directory=Path(args.config_dir).expanduser()
        if args.command=="list-usb":
            for d in devices(): print(d.port,d.description or "",d.usb_id or "(no stable USB identity)")
        elif args.command=="enroll":
            if not args.confirm_direct_usb:
                raise ValueError("Confirm direct SPE USB, amplifier manually ON in Standby RX, RF drive/PTT disabled; use --confirm-direct-usb")
            enroll(directory,args.role,args.port)
        elif args.command=="configure-login":
            configure_login(directory)
        else:
            stop=threading.Event()
            for sig in (signal.SIGINT,signal.SIGTERM):
                signal.signal(sig,lambda *_:stop.set())
            run(args,stop)
    except (ValueError,OSError,ImportError) as exc:
        print(f"ExpertRF: {exc}",file=sys.stderr)
        return 1
    return 0


if __name__=="__main__": raise SystemExit(main())
