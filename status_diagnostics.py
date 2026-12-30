"""Read-only modern SPE status descriptions and bounded per-session captures.

The two code tables follow SPE's Application Programmer's Guide, pp. 9-10.
Original 1K-FA uses a different binary protocol and has its own trace.
"""
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
import threading
import time

from app_version import VERSION

WARNING_CODES = {
    "N": "No warnings",
    "M": "Amplifier alarm",
    "A": "No selected antenna",
    "S": "Antenna SWR warning",
    "B": "No valid band",
    "P": "Power limit exceeded",
    "O": "Overheating",
    "Y": "ATU unavailable",
    "W": "Tuning with no power",
    "K": "ATU bypassed",
    "R": "Power switch held by remote",
    "T": "Combiner overheating",
    "C": "Combiner fault",
}
ALARM_CODES = {
    "N": "No alarms",
    "S": "SWR exceeding limits",
    "A": "Amplifier protection",
    "D": "Input overdrive",
    "H": "Excess overheating",
    "C": "Combiner fault",
}
LEGACY_WARNINGS = {"N": "No warning flag", "BAND": "Out of band",
                   "PROT": "Protection flag", "BUSY": "Tuning or menu busy"}
LEGACY_ALARMS = {"N": "No alarm flag", "ALARM": "Alarm flag set"}

STATUS_REQUEST_HEX = "55 55 55 01 90 90"
STATUS_HEADER = b"\xaa\xaa\xaa\x43"
WARNING_OFFSET = 67
ALARM_OFFSET = 69


def meanings(status):
    """Return raw codes and descriptions without ever treating unknown as clear."""
    if not status:
        return ("—", "No current status", "—", "No current status")
    warning, sep, alarm = status[-1].partition(" / ")
    if not sep:
        return ("?", "Unknown warning field", "?", "Unknown alarm field")
    if status[0] == "1K-FA":
        warning_table, alarm_table = LEGACY_WARNINGS, LEGACY_ALARMS
    else:
        warning_table, alarm_table = WARNING_CODES, ALARM_CODES
    return (warning, warning_table.get(warning, "Unknown warning code"),
            alarm, alarm_table.get(alarm, "Unknown alarm code"))


@dataclass(frozen=True)
class StatusCapture:
    number: int
    utc: str
    monotonic: float
    frame: bytes
    status: tuple | None
    error: str = ""
    elapsed_ms: float | None = None

    @property
    def checksum(self):
        """The checksum bytes do not move in the optional 76-byte format."""
        if len(self.frame) not in (75, 76) or not self.frame.startswith(STATUS_HEADER):
            return None
        return int.from_bytes(self.frame[71:73], "little"), sum(self.frame[4:71])

    def details(self):
        data = self.frame
        lines = [
            f"Sample {self.number} | {self.utc}",
            f"Status request: {STATUS_REQUEST_HEX}",
            f"Received bytes: {len(data)}",
            f"Parser: {'ACCEPTED' if self.status is not None else 'REJECTED'}",
        ]
        if self.elapsed_ms is not None:
            lines.append(f"Host status exchange: {self.elapsed_ms:.1f} ms")
        if self.checksum is not None:
            wire, calc = self.checksum
            lines.append(f"Checksum: received 0x{wire:04X}, calculated 0x{calc:04X} — "
                         f"{'MATCH' if wire == calc else 'MISMATCH'}")
        else:
            lines.append("Checksum: unavailable (no complete modern status frame)")
        if self.status is not None:
            w, wd, a, ad = meanings(self.status)
            # Work from the parsed final CSV fields to show the exact wire
            # character positions, including any nonstandard padding.
            _, warning_field, alarm_field, _ = data[4:71].rsplit(b",", 3)
            alarm_start = 70 - len(alarm_field)
            warning_start = alarm_start - 1 - len(warning_field)
            wo = warning_start + len(warning_field) - len(warning_field.lstrip())
            ao = alarm_start + len(alarm_field) - len(alarm_field.lstrip())
            lines.extend((
                f"Model: {self.status[0]} | {self.status[1]} | {self.status[2]}",
                f"Warning: {w} (0x{data[wo]:02X}, byte offset {wo}) — {wd}",
                f"Alarm:   {a} (0x{data[ao]:02X}, byte offset {ao}) — {ad}",
            ))
            # These are different documented ASCII fields. Preserve both wire
            # values, including padding, rather than deriving one from the other.
            fields = data[4:71].split(b",")
            for index, label, location in ((11, "ATU SWR", "before ATU / amplifier side"),
                                           (12, "Antenna SWR", "antenna side")):
                raw = fields[index]
                start = 4 + sum(len(field)+1 for field in fields[:index])
                lines.append(f"{label}: {raw.decode('ascii').strip()} — raw ASCII {raw.decode('ascii')!r}, "
                             f"bytes {start}–{start+len(raw)-1} ({location})")
            if self.status[2] == "RX":
                lines.append("RX: SWR fields are reported values, not live RF measurements.")
        else:
            lines.append(f"Rejected: {self.error or 'Invalid status'}")
            lines.append("Warning and alarm fields are not trusted for rejected frames.")
        lines += ["Raw HEX: " + (data.hex(" ").upper() or "(no reply bytes)"),
                  "Raw ASCII: " + (''.join(chr(c) if 32 <= c <= 126 else '.' for c in data)
                                   or "(no reply bytes)")]
        return "\n".join(lines)


class StatusHistory:
    """Retain the latest 600 status requests in RAM; never send or write a key."""
    def __init__(self, endpoint_label, limit=600):
        self.endpoint_label = endpoint_label
        self.entries = deque(maxlen=limit)
        self.lock = threading.Lock()
        self.count = 0

    def record(self, frame, status=None, error="", *, elapsed_ms=None):
        with self.lock:
            self.count += 1
            self.entries.append(StatusCapture(self.count, datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                                              time.monotonic(), bytes(frame), status, str(error), elapsed_ms))

    def snapshot(self):
        with self.lock:
            return tuple(self.entries), self.count

    def latest(self):
        with self.lock:
            return self.entries[-1] if self.entries else None

    def capture_at(self, stamp, status):
        """Return the capture corresponding to a published worker sample."""
        with self.lock:
            for item in reversed(self.entries):
                if item.monotonic <= stamp:
                    return item if item.status == status[:16] else None
        return None

    def report(self):
        entries, count = self.snapshot()
        lines = [f"M9XDT ExpertRF v{VERSION} — modern SPE status diagnostics",
                 f"Connection: {self.endpoint_label}",
                 "This is received status telemetry, not the amplifier alarm-history log.",
                 "Offsets are zero-based. Nonprintable ASCII bytes are shown as dots.",
                 f"Retained {len(entries)} of {count} captured status responses/attempts (latest first below).",
                 "The report is local until deliberately shared."]
        for entry in reversed(entries):
            lines.extend(("", entry.details()))
        return "\n".join(lines) + "\n"
