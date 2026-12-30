"""Documented SPE status and ordinary front-panel controls.

The connection is explicitly selected by the operator. No device discovery,
automatic reconnection, transmit keying or firmware upload is implemented here.
"""
from dataclasses import dataclass, field
import ipaddress
import select
import socket
import time
from legacy_protocol import LegacyPort, LegacyTrace, LEGACY_MODES, LEGACY_MODEL, allowed as legacy_allowed

REQUEST = bytes.fromhex("55 55 55 01 90 90")
HEADER = bytes.fromhex("AA AA AA 43")
LCD_REQUEST = bytes.fromhex("55 55 55 01 80 80")
LCD_HEADER = bytes.fromhex("AA AA AA 6A 01 95 FE")
BACKLIGHT_KEYS = {"light_on": 0x82, "light_off": 0x83}
MENU_KEYS = {"cat": 0x0E, "left": 0x0F, "right": 0x10, "set": 0x11}
UNVERIFIED_TAURUS = "1.0K-Taurus?"  # 10K is not the confirmed PK5 wire ID.
ALARM_LOG_MODELS = frozenset({"2K-FA", "1.3K-FA", "1.5K-FA", "1.5K-Taurus", "1.0K-Taurus"})
MODELS = {"13K": "1.3K-FA", "15K": "1.5K-FA", "20K": "2K-FA",
          "15T": "1.5K-Taurus", "10T": "1.0K-Taurus", "10K": UNVERIFIED_TAURUS}
ATU = {"a": "Enabled", "b": "Bypass", "t": "Tunable"}
EMPTY = "—"
LAN_PORT = 7388
LOCAL_NETWORKS = tuple(ipaddress.ip_network(value) for value in
                       ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                        "100.64.0.0/10", "127.0.0.0/8"))

# Standard front-panel actions, plus the firmware-traced PK1–PK5 alarm-log chord.
# No arbitrary key entry. The chord has separate page and state checks.
COMMANDS = {"standby": 0x0D, "operate": 0x0D, "input": 0x01,
            "antenna": 0x04, "power": 0x0B, "display": 0x0C,
            **BACKLIGHT_KEYS,
            "band_down": 0x02, "band_up": 0x03,
            "inductance_down": 0x05, "inductance_up": 0x06,
            "capacitance_down": 0x07, "capacitance_up": 0x08,
            "tune": 0x09, "atu_bypass": 0x09, "power_off": 0x0A,
            "clear_alarm_log": 0x12, **MENU_KEYS}


@dataclass(frozen=True)
class Endpoint:
    transport: str
    address: str
    legacy_mode: str = LEGACY_MODES[0]
    trace: LegacyTrace | None = field(default=None, compare=False, repr=False)

    @property
    def label(self):
        return (f"LAN {self.address}:{LAN_PORT}" if self.transport == "LAN"
                else f"Original 1K-FA RS-232 {self.address}" if self.transport == "LEGACY"
                else f"USB / serial {self.address}")


def lan_address(value):
    try:
        address = ipaddress.IPv4Address(value.strip())
    except ValueError as exc:
        raise ValueError("Enter the LAN-UNIT's IPv4 address") from exc
    if not any(address in network for network in LOCAL_NETWORKS):
        raise ValueError("Use a trusted local network or VPN address")
    return str(address)


class LanPort:
    def __init__(self, address):
        self.socket = socket.create_connection((lan_address(address), LAN_PORT), timeout=1.2)
        self.socket.settimeout(.08)

    def write(self, data):
        self.socket.sendall(data)
        return len(data)

    def read(self, count):
        try:
            data = self.socket.recv(count)
        except socket.timeout:
            return b""
        if not data:
            raise ConnectionError("LAN-UNIT disconnected")
        return data

    def reset_input_buffer(self):
        # Clear only already-buffered bytes, with a finite limit.
        for _ in range(32):
            if not select.select([self.socket], [], [], 0)[0]:
                return
            if not self.socket.recv(4096):
                raise ConnectionError("LAN-UNIT disconnected")
        raise OSError("Unexpected continuous LAN data")

    def close(self):
        self.socket.close()


def open_endpoint(endpoint):
    if endpoint.transport == "LAN":
        return LanPort(endpoint.address)
    if endpoint.transport not in ("USB", "LEGACY"):
        raise ValueError("Unknown connection type")
    import serial
    if endpoint.transport == "LEGACY":
        trace = endpoint.trace
        if trace is not None:
            trace.record("OPEN", "Opening serial port with DTR/RTS disabled; manual amplifier power required")
        port = serial.Serial(baudrate=9600, bytesize=8, parity="N", stopbits=1,
                             xonxoff=False, rtscts=False, dsrdtr=False, timeout=.08, write_timeout=.3)
        port.dtr = port.rts = False
        port.port = endpoint.address
        port.open()
        if trace is not None:
            trace.record("OPEN", "Port opened successfully")
        return LegacyPort(port, mode=endpoint.legacy_mode, trace=trace)
    port = serial.Serial(baudrate=115200, timeout=.08, write_timeout=.3)
    port.dtr = port.rts = False
    port.port = endpoint.address
    port.open()
    return port


USB_WAKE_TIMEOUT = 20.0
USB_WAKE_EXPERIMENTAL_MODELS = frozenset({"1.5K-Taurus", "1.0K-Taurus"})
USB_WAKE_MODELS = frozenset({"1.3K-FA", "1.5K-FA", "2K-FA"}) | USB_WAKE_EXPERIMENTAL_MODELS


def open_woken_endpoint(endpoint, stop, status_trace=None, *, expected_model, opener=None):
    """One explicitly requested modern SPE USB pulse, then verify and hand off.

    Caller must already have identified this direct USB amplifier and
    exclusively own the worker. Never use for ordinary connects or LAN/legacy.
    """
    if endpoint.transport != "USB" or expected_model not in USB_WAKE_MODELS or stop.is_set():
        raise ValueError("USB wake unavailable or cancelled")
    opener = opener or open_endpoint
    port = opener(endpoint)
    try:
        # Ronald Panetta WB2WGH's Node-RED sequence; Adrian relayed it.
        if stop.wait(.3):
            raise ValueError("USB wake cancelled")
        # Ian Ferrell independently demonstrates direct DTR/RTS signaling.
        port.dtr = True
        port.dtr = False
        port.rts = True
        if stop.wait(1.0):
            raise ValueError("USB wake cancelled")
        port.dtr = True
        port.rts = False
    except (OSError, ValueError):
        # On an incomplete pulse, request safe idle before releasing the port.
        for name in ("rts", "dtr"):
            try:
                setattr(port, name, False)
            except (OSError, ValueError):
                pass
        raise
    finally:
        port.close()
    deadline = time.monotonic() + USB_WAKE_TIMEOUT
    verify = None
    try:
        # Retry only connection/status, never the wake pulse.
        while not stop.is_set() and time.monotonic() < deadline:
            if verify is None:
                try:
                    verify = opener(endpoint)
                except OSError:
                    if stop.wait(.3):
                        break
                    continue
            try:
                status = read_status(verify, status_trace)
            except ValueError:
                if stop.wait(.15):
                    break
                continue
            if status[0] != expected_model:
                raise ValueError(f"Unexpected amplifier model after USB wake: expected {expected_model}, received {status[0]}")
            if stop.is_set():
                break
            connected, verify = verify, None
            return connected, status
        raise ValueError("USB wake sent; status unconfirmed or cancelled. Check amplifier.")
    finally:
        if verify is not None:
            verify.close()


def parse_status(packet, *, extended=False):
    # SPE Application Programmer's Guide, pp. 8-9.
    if len(packet) not in (75, 76) or not packet.startswith(HEADER) or packet[-2:] != b"\r\n":
        raise ValueError("Invalid status frame")
    if len(packet) == 76:
        # Only the separator after both checksum bytes is optional. The
        # original payload and checksum offsets are identical in both forms.
        if packet[73:74] != b"," or packet[5:8] not in (b"13K", b"15K", b"20K", b"15T", b"10T"):
            raise ValueError("Invalid 76-byte status frame")
    payload = packet[4:71]
    if sum(payload) != int.from_bytes(packet[71:73], "little"):
        raise ValueError("Status checksum failed")
    parts = payload.decode("ascii").split(",")
    if len(parts) != 21 or parts[0] or parts[-1]:
        raise ValueError("Invalid status fields")
    f = [v.strip() for v in parts[1:-1]]
    if (f[0] not in MODELS or f[1] not in ("S", "O") or f[2] not in ("R", "T")
            or len(f[6]) != 2 or not f[5].isdigit() or not f[6][0].isdigit()
            or f[4] not in ("1", "2") or f[8] not in ("L", "M", "H")
            or len(f[17]) != 1 or len(f[18]) != 1):
        raise ValueError("Unrecognised amplifier status")
    status = (MODELS[f[0]], "Operate" if f[1] == "O" else "Standby",
            f[2]+"X", f[5], f[9].lstrip("0") or "0", f[8], f[4],
            f[6][0], f[3] if f[3] != "x" else EMPTY, ATU.get(f[6][1], EMPTY),
            f[10], f[11], f[12], f[13], f[14], f[17]+" / "+f[18])
    # Dual dashboard only: keep the public 16-field status contract.
    if extended and f[0] == "20K":
        rx = f[7][0] if len(f[7]) == 2 and f[7][0] in "123456" and f[7][1] == "r" else EMPTY
        return status + (f[15], f[16], rx)
    return status


def read_frame(port, header, length, timeout=.75):
    data = bytearray()
    deadline = time.monotonic() + timeout
    need = length
    while time.monotonic() < deadline:
        data.extend(port.read(need))
        start = data.find(header)
        if start >= 0 and len(data) >= start+length:
            return bytes(data[start:start+length])
        need = length if start < 0 else start+length-len(data)
        if len(data) > length*4:
            data = data[-length:]
    raise ValueError("No complete reply")


def write_frame(port, frame):
    if port.write(frame) != len(frame):
        raise OSError("Incomplete write")


@dataclass(frozen=True)
class LCD:
    """Validated screen text, cursor and front-panel indicators."""
    lines: tuple[str, ...]
    highlights: tuple[tuple[int, int, int], ...]
    tune_lit: bool = False
    set_lit: bool = False


def _cell(byte):
    if 1 <= byte <= 0x5f:
        return chr(byte + 32)
    if 0x61 <= byte <= 0x7e:
        return chr(byte)
    # SPE uses custom cells, including parts of an image on the home screen.
    # Leave decorative artwork blank rather than guessing text or settings.
    return {0x8d: "─", 0x99: "◀", 0x9a: "▲", 0x9b: "▼", 0x9c: "▶",
            0xaa: "°", 0xae: "●"}.get(byte, " ")


def parse_lcd(packet):
    """Validate the observed 8 x 40 GetLCD format, including the cursor plane."""
    if (len(packet) != 371 or not packet.startswith(LCD_HEADER)
            or (sum(packet[7:369]) & 0xffff) != int.from_bytes(packet[369:], "little")):
        raise ValueError("Incomplete or invalid LCD frame")
    cells = "".join(map(_cell, packet[9:329]))
    lines = tuple(cells[i:i+40] for i in range(0, 320, 40))
    spans = []
    for row in range(8):
        start = None
        for column, bits in enumerate(packet[329:369] + b"\0"):
            if bits & (1 << row):
                if start is None:
                    start = column
            elif start is not None:
                spans.append((row, start, column))
                start = None
    # SPE Term 2K reads the active-low indicators in the high flag byte.
    # These bits are covered by the same checksum as the display.
    lamps = packet[8] ^ 0xff
    return LCD(lines, tuple(spans), bool(lamps & 0x40), bool(lamps & 0x20))


def read_lcd(port):
    if isinstance(port, LegacyPort):
        raise ValueError("Original 1K-FA uses a different display protocol")
    port.reset_input_buffer()
    write_frame(port, LCD_REQUEST)
    return parse_lcd(read_frame(port, LCD_HEADER, 371, timeout=.35))


def read_status(port, trace=None, *, extended=False):
    if isinstance(port, LegacyPort):
        return port.status()
    started = time.perf_counter()
    data = bytearray()
    packet = None
    try:
        port.reset_input_buffer()
        write_frame(port, REQUEST)
        deadline = time.monotonic() + .75
        # pySerial waits for the entire requested byte count. Read the optional
        # final LF separately to avoid an 80 ms timeout on every standard reply.
        need = 75
        while time.monotonic() < deadline:
            data.extend(port.read(need))
            start = data.find(HEADER)
            if start >= 0:
                candidate = data[start:]
                length = 76 if candidate[73:74] == b"," else 75
                need = length - len(candidate)
                if need <= 0:
                    packet = bytes(candidate[:length])
                    result = parse_status(packet, extended=extended)
                    if trace is not None:
                        trace.record(packet, result[:16], elapsed_ms=(time.perf_counter()-started)*1000)
                    return result
            if len(data) > 304:
                data = data[-76:]
        raise ValueError("No valid complete status reply")
    except (OSError, ValueError) as exc:
        if trace is not None:
            trace.record(packet if packet is not None else bytes(data), error=str(exc),
                         elapsed_ms=(time.perf_counter()-started)*1000)
        raise


def tune_context(status):
    """Bind confirmation to the same model, band, input, antenna, bank and ATU."""
    return (status[0], status[3], *status[6:10])


def panel_tune_case(status):
    """Some 2K-FA owners report a working front key despite the 't' flag."""
    return bool(status and status[0] == "2K-FA" and status[9] == "Tunable")


def tune_block_reason(status):
    if not status:
        return "Connect to the amp"
    if status[0] in (LEGACY_MODEL, "1.0K-Taurus", UNVERIFIED_TAURUS):
        return "TUNE requires model-specific hardware verification"
    if status[2] != "RX":
        return "Return to RX"
    # Warning codes (notably antenna SWR) are not an alarm and must not
    # prevent using TUNE to correct the mismatch. The amplifier supplies
    # the real warning/ alarm status independently of the key handler.
    if status[-1].partition(" / ")[2] != "N":
        return "Check amplifier alarm"
    if status[1] != "Standby":
        return "Select Standby"
    if len(status[7]) != 1 or status[7] not in ("123456" if status[0] == "2K-FA" else "1234"):
        return "Select a TX antenna"
    if status[9] == "Bypass":
        return "ATU bypassed • use SET → ANTENNA"
    if status[9] not in ("Enabled", "Tunable"):
        return "ATU state unknown"
    return ""


def setup_display(screen):
    """Only positively recognised SET pages block the dashboard TUNE key."""
    if screen is None:
        return False
    title = screen.lines[0].strip(" ─").upper()
    return screen.set_lit or title.startswith(("SET", "ANTENNA", "SELECT", "MANUAL", "CAT ", "ALARMS"))


def normal_display(screen):
    """Recognise the amp's main display without treating SET pages as home."""
    if screen is None or setup_display(screen):
        return False
    lines = [line.strip(" ─").upper() for line in screen.lines]
    return (any(line in ("STANDBY", "OPERATE") for line in lines[:5])
            or all(word in lines[6].split() for word in ("BAND", "ANT", "OUT", "TEMP")))


def alarm_log_display(screen):
    """Require the actual modern SPE history page, not the SET menu list."""
    if screen is None or not screen.lines:
        return False
    lines = [line.strip(" ─").upper() for line in screen.lines]
    return lines[0] == "ALARMS LOG" and "CLEAR HISTORY" in " ".join(lines) and "[TUNE] & [OP]" in " ".join(lines)


def alarm_log_empty(screen):
    return bool(screen and screen.lines[0].strip(" ─").upper() == "ALARMS LOG"
                and any("BUFFER EMPTY" in line.upper() for line in screen.lines))


def control_allowed(action, status):
    if action == "clear_alarm_log":
        return bool(status and status[0] in ALARM_LOG_MODELS and status[1] == "Standby"
                    and status[2] == "RX" and status[-1].partition(" / ")[2] == "N")
    if status and status[0] == LEGACY_MODEL:
        return legacy_allowed(action, status)
    if status and status[0] == UNVERIFIED_TAURUS:
        return False  # Ambiguous 10K wire ID stays monitor-only.
    if status and status[0] == "1.0K-Taurus":
        # PK5 emits 10T for the Taurus. Enable only the history navigation
        # keys pending physical testing; do not unlock RF-related controls.
        return action in (*MENU_KEYS, "display") and status[1:3] == ("Standby", "RX")
    if action not in COMMANDS or not status or status[2] != "RX":
        return False
    if action == "standby":
        return status[1] == "Operate"
    if action == "tune":
        return not tune_block_reason(status)
    if action == "atu_bypass":
        # Inside SET / ANTENNA the very same key edits the highlighted slot.
        return status[1] == "Standby" and status[-1] == "N / N"
    if action == "operate":
        # The 2K-FA can continue reporting S/N after matching the antenna.
        # Permit an explicitly confirmed mode key, not PTT. Other warnings
        # and every genuine alarm still block entering Operate.
        return status[1] == "Standby" and status[-1] in ("N / N", "S / N")
    if action in ("inductance_down", "inductance_up", "capacitance_down", "capacitance_up"):
        return status[1] == "Standby" and status[-1] == "N / N" and status[9] == "Enabled"
    # These are ordinary front-panel keys, not RF-enable commands. In RX
    # the amp decides whether a given key is meaningful (including during
    # an alarm). In particular SET and navigation must remain usable to
    # inspect alarms. Keep the separate TUNE, OPERATE and manual ATU checks.
    return True


class _AckError(ValueError):
    """Missing or invalid reply after a complete key write."""


def _press_once(port, action):
    """Acknowledge one key. Retrying could undo the action."""
    code = COMMANDS[action]
    body = bytes((code, code))
    write_frame(port, b"\x55\x55\x55\x01" + body)
    # Check the ACK before claiming the command was received.
    ack = b"\xAA\xAA\xAA\x01" + body
    try:
        reply = read_frame(port, b"\xAA\xAA\xAA\x01", 6, timeout=.75)
    except ValueError as exc:
        raise _AckError(str(exc)) from exc
    if reply != ack:
        raise _AckError("Unexpected acknowledgment")


def perform_control(port, action, stop, expires, *, cancelled=None, model=None, expected_tune=None,
                    check_home=False, on_tune_ack=None, status_trace=None):
    """Read fresh status before each authorised front-panel key."""
    if isinstance(port, LegacyPort):
        if action == "clear_alarm_log":
            return port.status(), "Alarm log clear unavailable for legacy amplifier"
        return port.control(action, stop, expires, cancelled=cancelled, model=model,
                            expected_tune=expected_tune)
    def expired():
        return stop.is_set() or time.monotonic() > expires or (cancelled and cancelled.is_set())

    auto = action == "tune"
    # The direct key does not need a recognised home-screen heading or an
    # extinguished lamp. A known setup page is different: 0x09 can edit
    # the selected antenna's bypass setting there.
    problem = ""
    if action == "clear_alarm_log" and not expired():
        if cancelled is None or model not in ALARM_LOG_MODELS:
            problem = "Open a supported amplifier alarm log menu first"
        else:
            try:
                screen = read_lcd(port)
            except ValueError:
                screen = None
            if not alarm_log_display(screen):
                problem = "Alarm history page not confirmed"
    if auto and check_home and not expired():
        try:
            screen = read_lcd(port)
        except ValueError:
            screen = None
        if setup_display(screen):
            problem = "Exit SET on the amp first"
    status = read_status(port, status_trace)
    if expired():
        return status, "Request expired"
    if model and model != status[0]:
        return status, "Amplifier changed • no key sent"
    if auto or action == "atu_bypass":
        if action == "atu_bypass" and cancelled is None:
            return status, "Wrong TUNE context • no key sent"
        if expected_tune is not None and tune_context(status) != expected_tune:
            return status, "Tuning selection changed • no key sent"
    if action == "operate" and expected_tune is not None and tune_context(status) != expected_tune:
        return status, "Amplifier selection changed • no key sent"
    if problem:
        return status, problem + " • no key sent"
    if auto and (reason := tune_block_reason(status)):
        return status, reason + " • TUNE not sent"
    if not control_allowed(action, status) or (cancelled is not None and not control_allowed("set", status)):
        return status, "Control unavailable in current amplifier state"
    if expired():
        return status, "Request expired"
    if action in BACKLIGHT_KEYS:
        # Backlight commands are independent of SET. Status has no backlight
        # field. Only an exact ACK proves receipt, never the LCD brightness.
        label = "ON" if action == "light_on" else "OFF"
        try:
            _press_once(port, action)
        except _AckError:
            # A missing or mismatched echo is inconclusive. Ask for status
            # once, never repeat the light command or relax other key checks.
            if stop.is_set():
                raise
            note = f"LCD {label} unconfirmed • no matching reply"
        else:
            note = f"LCD {label} acknowledged • check the amplifier display"
        result = read_status(port, status_trace)
        if result[0] != status[0]:
            raise ValueError("Amplifier changed during backlight request")
        return result, note
    if action == "clear_alarm_log":
        try:
            _press_once(port, action)
        except _AckError:
            # Never replay an unacknowledged history deletion.
            return read_status(port, status_trace), "Clear log unconfirmed • no retry; check the amplifier LCD"
        result = read_status(port, status_trace)
        if result[0] != status[0]:
            raise ValueError("Amplifier changed during alarm history request")
        try:
            after = read_lcd(port)
        except ValueError:
            after = None
        note = ("Alarm history empty • live status refreshed" if alarm_log_empty(after)
                else "Clear log acknowledged • check the amplifier LCD")
        return result, note
    _press_once(port, action)
    if auto and on_tune_ack is not None:
        on_tune_ack()
    if action == "power_off":
        return None, "Power-off acknowledged • reconnect manually when powered on"
    result = read_status(port, status_trace)
    if action == "tune":
        return result, "TUNE acknowledged"
    if action == "atu_bypass":
        return result, "TUNE acknowledged • check the highlighted antenna’s b marker"
    if action in MENU_KEYS:
        return result, f"Acknowledged {action.upper()} • check the amplifier display"
    if action in ("standby", "operate") and result[1].lower() != action:
        return result, "Acknowledged; requested mode not confirmed"
    return result, "Acknowledged • status refreshed"

