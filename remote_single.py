"""Remote adapter for the existing Live amplifier worker.

Implements the narrow Station interface consumed by RemoteHub. Only the Tk
owner reads the monitor's mutable state. The worker owns the physical port and
executes the same fresh-status Operation used by the dual dashboard.
"""
from dataclasses import dataclass
import queue
import time
from dual_amp import Snapshot, Operation, MAX_AGE, dual_control_allowed
from remote_gateway import ACTIONS
from remote_panel import RemotePanel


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

    def enabled(self, target, action, current=None):
        m = self.monitor
        states = self.current() if current is None else current
        link = self.links.get("A")
        return bool(target == "A" and action in ACTIONS and link
                    and m.feeds.get("amp") is link.feed and not m.pending
                    and m.menu is None and not m.tune_lit
                    and dual_control_allowed(action,states.get("A")))

    def issue(self, target, action, *, expires=None):
        self.sync()
        states = self.current()
        if not self.enabled(target,action,states):
            raise ValueError("Live amplifier state changed or control unavailable")
        link = self.links["A"]
        op = Operation("A",action,False,{"A":link},states,lambda _:False,expires)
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


class SingleRemote:
    """RemotePanel host using the real single-monitor connection, no simulator."""
    bench = None

    def __init__(self, monitor):
        self.monitor = monitor
        self.page = monitor.panel
        self.remote_button = monitor.remote_button
        self.station = SingleStation(monitor)
        self.panel = RemotePanel(self)

    def remote_start_guard(self):
        guard = getattr(self.monitor,"remote_server_guard",None)
        return guard() if guard else ""

    def show(self):
        self.station.sync()
        self.panel.show()

    def tick(self):
        self.station.sync()
        self.panel.tick()

    def stop(self):
        self.panel.stop()
