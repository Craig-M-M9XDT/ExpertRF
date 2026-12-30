"""AmpSuite unattended station owner, independent of Tk and LCD menus."""
from amp_connection import Endpoint, open_endpoint, open_woken_endpoint, read_status
from dual_amp import Station, devices, match_usb, port_identity
from station_recovery import Recovery


class UsbBackend:
    def __init__(self,station,role,known,scanner=devices,opener=open_endpoint,waker=open_woken_endpoint):
        self.station,self.role,self.known=station,role,known
        self.scanner,self.opener,self.waker=scanner,opener,waker

    def current(self):
        return self.station.current().get(self.role)

    def busy(self):
        return self.station.busy(self.role)

    def stop(self):
        self.station.disconnect(self.role,"Connection stopped")

    def verified_open(self,device):
        current=match_usb(self.known.usb_id,self.scanner())
        if not current or port_identity(current.port)!=port_identity(device.port):
            raise ValueError("Enrolled USB device moved, absent or ambiguous; reopen using its current identity")
        return self.opener(Endpoint("USB",current.port))

    def ordinary_open(self,device,_settings):
        port=self.verified_open(device)
        try:
            if read_status(port)[0]!=self.known.model:
                raise ValueError("Unexpected amplifier model")
            return port
        except BaseException:
            port.close()
            raise

    def wake_open(self,device,stop,history):
        # A silent serial port is NOT proof of power-off. The browser expressly
        # requests one wake. If status is already available, don't pulse.
        port=self.verified_open(device)
        try:
            try: status=read_status(port,history)
            except ValueError: status=None
            if status is not None:
                if status[0]!=self.known.model:
                    raise ValueError("Unexpected amplifier model")
                connected,port=port,None
                return connected
        finally:
            if port is not None: port.close()
        def open_checked(_endpoint):
            if stop.is_set(): raise ValueError("USB wake cancelled")
            return self.verified_open(device)
        port,_=self.waker(Endpoint("USB",device.port),stop,history,
                          expected_model=self.known.model,opener=open_checked)
        return port

    def connect(self,device,wake_model=None):
        if device.usb_id!=self.known.usb_id or (wake_model and wake_model!=self.known.model):
            raise ValueError("Unenrolled USB device")
        self.station.connect(self.role,device,wake_opener=self.wake_open if wake_model else None)

    def matches_current(self,device):
        link=self.station.links.get(self.role)
        return bool(link and link.device.usb_id==device.usb_id and
                    port_identity(link.device.port)==port_identity(device.port))

    def power_off(self):
        device=match_usb(self.known.usb_id,self.scanner())
        if not device or not self.matches_current(device):
            raise ValueError("Enrolled USB identity changed")
        return self.station.issue(self.role,"power_off")


class HeadlessStation(Station):
    def __init__(self,known,*,scanner=devices,opener=open_endpoint,waker=open_woken_endpoint,allow=False):
        if not known or set(known)-{"A","B"} or "A" not in known or len({x.usb_id for x in known.values()})!=len(known):
            raise ValueError("Enroll Amp A and optionally a different Amp B")
        super().__init__(self.open_enrolled)
        self.single=len(known)==1
        self.backends={r:UsbBackend(self,r,k,scanner,opener,waker) for r,k in known.items()}
        self.recovery={r:Recovery(b,known[r],scanner=scanner,allow=allow) for r,b in self.backends.items()}

    def open_enrolled(self,device,settings):
        for b in self.backends.values():
            if b.known.usb_id==device.usb_id:
                return b.ordinary_open(device,settings)
        raise ValueError("Unenrolled USB device")

    def cycle(self,hub=None):
        self.pump()
        # Defer read-only automatic opens while an operator command is active.
        permit_auto=not (hub and hub.pending)
        for recovery in self.recovery.values():
            recovery.tick(permit_auto=permit_auto)
        if hub: hub.tick(self)

    def close(self):
        for rec in self.recovery.values(): rec.close()
        self.shutdown()
        for link in self.closing.values():
            link.worker.join(2)
