"""SPE monitor, documented front-panel controls and local segment lookup."""
import queue
import math
import socket
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import webbrowser

from app_version import VERSION
from firmware_core import BANDS
from band_order import segment_key
from analogue_meters import AnalogueMeter, meter_readings, DEMO_STATUS, rf_reading
from platform_ui import serial_field, ui_font
from meter_samples import MeterSamples
from meter_scales import LEVELS, STANDBY_SCALES, display_status, level_labels, power_face, temperature_face
from display_updates import DisplayUpdates
from status_diagnostics import StatusHistory, meanings
from amp_menu import AmpMenu
from legacy_protocol import (LegacyPort, LegacyTrace, LegacyReplyError, LEGACY_MODES,
                             STARTUP_TIMEOUT, STALE_STATUS_TIMEOUT, SESSION_WATCHDOG_TIMEOUT)
from meter_appearance import (AppearanceDialog, Wallpaper, load_appearance, FRAME_RATES, RETURN_TIMES, RF_MODES, TEMP_SCALES, METER_LAYOUTS,
                              save_appearance)
from amp_connection import (BACKLIGHT_KEYS, EMPTY, Endpoint, LEGACY_MODEL, UNVERIFIED_TAURUS, ALARM_LOG_MODELS, lan_address, setup_display, panel_tune_case,
                            read_lcd, tune_context, tune_block_reason, open_endpoint, read_status,
                            perform_control, control_allowed, open_woken_endpoint, USB_WAKE_TIMEOUT, USB_WAKE_MODELS, USB_WAKE_EXPERIMENTAL_MODELS)

from usb_wake_memory import WakeMemory
from telemetry_cadence import POLL_INTERVAL, TX_POLL_INTERVAL, FAST_USB_MODELS, telemetry_interval

LEGACY_RECOVERING = "Recovering legacy status"


def recover_legacy_status(port, stop, events, error):
    """One read-only recovery on the same established handle; never replay keys."""
    if not isinstance(port, LegacyPort) or not port.established or stop.is_set():
        raise error
    port._log("RECOVERY", f"{error}; one read-only status attempt, no mode or key replay")
    events.put((time.monotonic(), None, f"{LEGACY_RECOVERING}: {error}", False))
    try:
        value = read_status(port)
    except (OSError, ValueError) as exc:
        port._log("RECOVERY FAILED", str(exc))
        raise
    port._log("RECOVERY", "Fresh validated status restored")
    return value
# Ordinary front-panel keys remain available even with the LCD viewer open.
# RF mode changes and manual L/C remain separate from the setup keypad.
MENU_INDEPENDENT = {"standby", "display", "power_off", "input", "antenna",
                    "band_down", "band_up", "power", *BACKLIGHT_KEYS}

def rig_frequency():
    with socket.create_connection(("127.0.0.1", 4532), timeout=.4) as conn:
        conn.sendall(b"f\n")
        with conn.makefile("rb") as stream:
            line = stream.readline(32)
        if not line.endswith(b"\n") or not line.strip().isdigit() or int(line) <= 0:
            raise ValueError("No frequency from rigctld")
        return int(line) // 1000


class TuneLight:
    """Mirror the validated LCD TUNE flag, including physical-panel changes.

    A failed read is not evidence the lamp went out. Retry with backoff;
    never send a key or infer a lamp state from a key acknowledgement.
    """
    def __init__(self, updates, screens=None):
        self.updates = updates
        self.screens = screens
        self.lit = None
        self.next_read = 0

    def start(self):
        # An acknowledgement is not a lamp state or a tuning result.
        self.next_read = 0

    def screen_read(self, screen):
        now = time.monotonic()
        self.next_read = now + (.4 if screen is not None else 1.5)
        if self.screens is not None:
            # Bounded latest-frame mailbox; no additional serial LCD polling.
            try: self.screens.get_nowait()
            except queue.Empty: pass
            try: self.screens.put_nowait((now,screen))
            except queue.Full: pass
        if screen is None:
            if self.lit is not None:
                self.lit = None
                self.updates.put((None, ""))
            return
        if screen.tune_lit != self.lit:
            previous, self.lit = self.lit, screen.tune_lit
            self.updates.put((self.lit, "TUNE light ON" if self.lit else
                              "TUNE light OFF" if previous is True else ""))

    def observe(self, port, status):
        if status[0] in (LEGACY_MODEL, "1.0K-Taurus", UNVERIFIED_TAURUS) or time.monotonic() < self.next_read:
            return
        try:
            screen = read_lcd(port)
        except ValueError:
            screen = None
        self.screen_read(screen)


def poll(stop, events, endpoint, controls, lights, status_trace=None, wake_model=None, endpoint_opener=None, screens=None):
    port = None
    try:
        if endpoint:
            if wake_model is not None:
                value=None
                if endpoint_opener:
                    # A remote wake is explicit, but don't pulse if the enrolled
                    # amplifier already answers a normal status request.
                    port=endpoint_opener(endpoint)
                    try:
                        try: value=read_status(port,status_trace)
                        except ValueError: value=None
                        if value is not None and value[0]!=wake_model:
                            raise ValueError("Unexpected amplifier model before remote wake")
                    finally:
                        if value is None:
                            port.close()
                            port=None
                if value is None:
                    if endpoint_opener:
                        port,value=open_woken_endpoint(endpoint, stop, status_trace, expected_model=wake_model,opener=endpoint_opener)
                    else:
                        port,value=open_woken_endpoint(endpoint, stop, status_trace, expected_model=wake_model)
                events.put((time.monotonic(), value, f"Power on • fresh {wake_model} status verified", True))
            else:
                port = (endpoint_opener or open_endpoint)(endpoint)
            if isinstance(port, LegacyPort):
                port.stop = stop
        due = time.monotonic()
        lamp = TuneLight(lights,screens)
        while not stop.is_set():
            if endpoint:
                # Keep one serial owner. A click wakes the worker between polls.
                try:
                    command = controls.get(timeout=max(0, due-time.monotonic()))
                except queue.Empty:
                    command = None
                if stop.is_set():
                    return
                if command and command[0] == "lcd":
                    _, argument, cancelled, expected, physical = command
                    if not cancelled.is_set():
                        try:
                            screen = read_lcd(port)
                        except ValueError:
                            screen = None  # Status-only devices still work.
                        lamp.screen_read(screen)
                        argument.put((time.monotonic(), screen))
                    # Menu traffic may be continuous on a slow link. Never
                    # let consecutive LCD reads starve the scheduled status.
                    if stop.is_set():
                        return
                    if time.monotonic() < due:
                        continue
                    command = None
                if command:
                    action, argument, cancelled, expected, physical = command
                    completion = True
                    if screens is not None:
                        try: screens.get_nowait()
                        except queue.Empty: pass
                        screens.put_nowait((time.monotonic(),None))
                        lamp.next_read=0
                    try:
                        if action == "remote":
                            value, note, ok = physical.perform("A",port)
                            # Operation uses the dual 2K extensions internally;
                            # preserve Live amplifier's 16-field public status.
                            value = value[:16] if value is not None else None
                            completion = (physical,ok)
                        else:
                            value, note = perform_control(port, action, stop, argument,
                                                          cancelled=cancelled, model=expected[0],
                                                          expected_tune=tune_context(expected),
                                                          check_home=action == "tune",
                                                          on_tune_ack=lamp.start, status_trace=status_trace)
                    except LegacyReplyError as exc:
                        # Only the reply failed. One status refresh may recover
                        # the existing session, but the command is never replayed.
                        try:
                            value = recover_legacy_status(port, stop, events, exc)
                        except (ValueError, OSError) as recovery_error:
                            message = f"{exc}; recovery failed: {recovery_error}"
                            if endpoint.trace is not None:
                                endpoint.trace.record("COMMAND ERROR", message)
                            events.put((time.monotonic(), None,
                                        "Command outcome uncertain: " + message, True))
                            return
                        note = "Command unconfirmed • fresh status restored; key not retried"
                    except (ValueError, OSError) as exc:
                        # The key may have reached the amplifier. Never resend.
                        if endpoint.trace is not None:
                            endpoint.trace.record("COMMAND ERROR", str(exc))
                        events.put((time.monotonic(), None,
                                    "Command outcome uncertain: " + str(exc), True))
                        return
                    events.put((time.monotonic(), value, note, completion))
                    if value is None:
                        return
                    due = time.monotonic() + POLL_INTERVAL
                else:
                    started = time.monotonic()
                    try:
                        value = read_status(port, status_trace)
                    except LegacyReplyError as exc:
                        value = recover_legacy_status(port, stop, events, exc)
                    events.put((time.monotonic(), value, "", False))
                    finished = time.monotonic()
                    due = max(started + telemetry_interval(endpoint, value, finished-started),
                              finished + .02)
                # A queued operator/menu request takes precedence over the
                # opportunistic LCD lamp poll. The same worker owns every read.
                if not stop.is_set() and controls.empty():
                    lamp.observe(port, value)
            else:
                try:
                    value = rig_frequency()
                    events.put((time.monotonic(), value, "", False))
                except (ValueError, OSError) as exc:
                    events.put((time.monotonic(), None, str(exc), False))
                stop.wait(.4)
    except (ImportError, OSError, ValueError) as exc:
        if endpoint and endpoint.trace is not None:
            endpoint.trace.record("ERROR", str(exc))
        events.put((time.monotonic(), None, str(exc), False))
    finally:
        if port:
            try:
                port.close()
            except (OSError, ValueError) as exc:
                if endpoint and endpoint.trace is not None:
                    endpoint.trace.record("CLOSE ERROR", str(exc))


def segment_rows(image):
    if image is None:
        return []
    unknown = all(row.filter == 0 for row in image.sub)
    return [(BANDS[r.band] if 0 <= r.band < len(BANDS) else str(r.band),
             r.low, r.high, r.slot, "0 (unconfirmed)" if unknown else r.filter)
            for r in sorted(image.sub, key=segment_key)]


def matches(rows, khz):
    return [i for i, row in enumerate(rows) if row[1] <= khz <= row[2]]


class Monitor:
    def __init__(self, notebook):
        self.connection_guard = None
        self.remote_server_guard = None
        self.remote = None
        panel = self.panel = ttk.Frame(notebook, padding=12)
        notebook.add(panel, text="Live amplifier")
        self.feeds = {}
        self.retired = []
        self.endpoint = None
        self.wake_endpoint = None  # Fresh session or uniquely identified previously verified device.
        self.wake_memory = WakeMemory()
        self.wake_scan_at = 0.
        self.wake_recorded = None
        self.wake_model = None
        self.legacy_trace = None
        self.status_history = None
        self.status_view_state = None
        self.latest = None
        self.pending = None
        self.backlight_result = ""
        self.tune_lit = False
        self.menu = None
        self.controls = {}
        self.ui_updates = DisplayUpdates()
        self.samples = MeterSamples()
        self.animation = None
        self.motion_context = None
        self.demo_start = self.demo_due = None
        self.appearance = load_appearance()
        self.wallpaper = Wallpaper()
        self.appearance_dialog = None
        if self.appearance.background:
            try:
                self.wallpaper.load(self.appearance.background)
            except (ImportError, OSError, ValueError):
                self.appearance.background = ""
        # Connection details live in the settings window. Only the session
        # state and explicit connect/disconnect action remain on the dashboard.
        bar = ttk.Frame(panel)
        bar.pack(fill="x", pady=(0, 7))
        self.status = ttk.Label(bar, text="Offline", style="Small.TLabel")
        self.status.pack(side="left", fill="x", expand=True)
        self.connect = ttk.Button(bar, text="Connect", style="Chrome.TButton", width=0,
                                  command=self.toggle_port)
        self.connect.pack(side="right")
        self.remote_button = ttk.Button(bar,text="Remote…",style="Chrome.TButton",width=0,command=self.open_remote)
        self.remote_button.pack(side="right",padx=6)
        self.power_on = ttk.Button(bar, text="USB Power on", style="Operate.TButton", width=0,
                                   command=self.request_power_on, state="disabled")
        self.power_on.pack(side="right", padx=6)
        ttk.Button(bar, text="App settings", style="Chrome.TButton", width=0,
                   command=self.open_settings).pack(side="right", padx=6)
        self.menu_button = ttk.Button(bar, text="Amp menu", style="Accent.TButton", width=0,
                                      command=self.open_menu, state="disabled")
        self.menu_button.pack(side="right")
        self.tune_hint = ttk.Label(bar, text="", style="Small.TLabel")
        self.tune_hint.pack(side="right", padx=12)
        face = ttk.Frame(panel, style="Face.TFrame", padding=6)
        face.pack(fill="x")
        # Keep indices aligned with the wire data, including the unused field 11.
        self.values = {}
        self.readout_titles = {}
        for i, title in enumerate(("EXPERT", "MODE", "RX / TX", "BAND ID", "OUT W", "LEVEL",
                                   "INPUT", "TX ANT", "BANK", "ATU", "ATU SWR", None,
                                   "PA V", "PA A", "TEMP", "WARN / ALARM")):
            if title is None:
                continue
            col, row = i % 8, i // 8
            span = 2 if i == 10 else 1
            face.columnconfigure(col, weight=1, uniform="readout")
            self.readout_titles[i] = ttk.Label(face, text=title, anchor="center", style="Meter.TLabel")
            self.readout_titles[i].grid(row=row*2, column=col, columnspan=span, sticky="ew", pady=(5, 0))
            value = ttk.Label(face, text=EMPTY, width=1, anchor="center", style="Value.TLabel")
            value.grid(row=row*2+1, column=col, columnspan=span, sticky="ew", pady=(0, 5))
            self.values[i] = value
        # The compact raw code readout stays intact. Show the actual decoded
        # warning and alarm independently. Wire evidence lives in Settings.
        status_line = ttk.Frame(face)
        status_line.grid(row=4, column=0, columnspan=8, sticky="ew", pady=(4, 1))
        status_line.columnconfigure(0, weight=1)
        status_line.columnconfigure(1, weight=1)
        self.warning_description = ttk.Label(status_line, text="Warning: —", style="Small.TLabel",
                                             anchor="w", width=1, wraplength=300)
        self.warning_description.grid(row=0, column=0, sticky="ew", padx=(3, 8))
        self.alarm_description = ttk.Label(status_line, text="Alarm: —", style="Small.TLabel",
                                           anchor="w", width=1, wraplength=300)
        self.alarm_description.grid(row=0, column=1, sticky="ew", padx=(3, 8))
        commands = self.command_panel = ttk.Frame(panel)
        commands.pack(fill="x", pady=(7, 3))
        keys = (
            ("input", "Input", "TButton"), ("antenna", "Antenna", "TButton"),
            ("band_down", "Band −", "TButton"), ("band_up", "Band +", "TButton"),
            ("inductance_down", "L −", "TButton"), ("inductance_up", "L +", "TButton"),
            ("capacitance_down", "C −", "TButton"), ("capacitance_up", "C +", "TButton"),
            ("standby", "Standby", "TButton"), ("operate", "Operate", "Operate.TButton"),
            ("power", "Power level", "TButton"), ("display", "Display", "TButton"),
            ("power_off", "Power off", "Shutdown.TButton"),
            ("tune", "TUNE", "Accent.TButton"),
        )
        for index, (action, label, style) in enumerate(keys):
            self.add_control(commands, action, label, style, index // 8, index % 8)
        self.vendor_buttons = []
        for col, name in enumerate(("AUX 1 (SPE)", "AUX 2 (SPE)"), 6):
            button = ttk.Button(commands, text=name, width=0, command=self.open_web)
            button.grid(row=1, column=col, sticky="ew", padx=2, pady=2)
            button.state(["disabled"])
            self.vendor_buttons.append(button)
        self.control_note = ttk.Label(panel, text="Connect for controls • TUNE uses the amp connection. AUX opens the SPE LAN web panel.",
                                      style="Small.TLabel")
        self.control_note.pack(fill="x", pady=(0, 3))

        # Build once; hiding Settings preserves preferences and diagnostics.
        self.settings = tk.Toplevel(panel)
        self.settings.withdraw()
        self.settings.title("Live amplifier settings")
        self.settings.protocol("WM_DELETE_WINDOW", self.close_settings)
        self.settings.bind("<Escape>", lambda _: self.close_settings())
        self.settings.geometry("860x540")
        self.settings.minsize(720, 500)
        settings_body = ttk.Frame(self.settings, padding=12)
        settings_body.pack(fill="both", expand=True)
        settings_footer = ttk.Frame(settings_body)
        settings_footer.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Button(settings_footer, text="Done", style="Accent.TButton",
                   command=self.close_settings).pack(side="right")
        self.settings_tabs = ttk.Notebook(settings_body)
        self.settings_tabs.pack(fill="both", expand=True)
        self.connection_tab = ttk.Frame(self.settings_tabs, padding=18)
        options = self.front_panel_tab = ttk.Frame(self.settings_tabs, padding=14)
        self.diagnostics_tab = ttk.Frame(self.settings_tabs, padding=14)
        self.settings_tabs.add(self.connection_tab, text="Connection")
        self.settings_tabs.add(options, text="Front panel")
        self.settings_tabs.add(self.diagnostics_tab, text="Status diagnostics")
        fields = self.connection_tab
        fields.columnconfigure(1, weight=1)
        ttk.Label(fields, text="Connection type").grid(row=0, column=0, sticky="w", padx=(0, 18), pady=8)
        self.transport = ttk.Combobox(fields, values=("USB / serial", "Original 1K-FA RS-232", "SPE LAN-UNIT"),
                                      state="readonly", width=28)
        self.transport.set("USB / serial")
        self.transport.grid(row=0, column=1, sticky="w", pady=8)
        self.transport.bind("<<ComboboxSelected>>", self.transport_changed)
        serial_label, serial_hint = serial_field()
        self.endpoint_label = ttk.Label(fields, text=serial_label)
        self.endpoint_label.grid(row=1, column=0, sticky="w", padx=(0, 18), pady=8)
        self.port_selection = tk.StringVar()
        self.port = ttk.Combobox(fields, width=22, postcommand=self.scan, textvariable=self.port_selection)
        self.port.grid(row=1, column=1, sticky="w", pady=8)
        self.address = ttk.Entry(fields, width=24)
        self.address.grid(row=1, column=1, sticky="w", pady=8)
        self.address.grid_remove()
        self.scan()
        self.browser = ttk.Button(fields, text="Open SPE LAN web panel", command=self.open_web)
        self.browser.grid(row=2, column=1, sticky="w", pady=8)
        self.browser.state(["disabled"])
        self.browser.grid_remove()
        self.connection_hint = ttk.Label(fields, text=serial_hint,
                                         wraplength=560, style="Small.TLabel")
        self.connection_hint.grid(row=3, column=0, columnspan=2, sticky="w", pady=12)
        self.connection_error = ttk.Label(fields, text="", foreground="#FFB84D", wraplength=560)
        self.connection_error.grid(row=4, column=0, columnspan=2, sticky="w", pady=5)
        self.legacy_mode_label = ttk.Label(fields, text="Original 1K-FA receive mode")
        self.legacy_mode_label.grid(row=5, column=0, sticky="w", pady=5, padx=(0, 18))
        self.legacy_mode = ttk.Combobox(fields, values=LEGACY_MODES, state="readonly", width=30)
        self.legacy_mode.set(LEGACY_MODES[0])
        self.legacy_mode.grid(row=5, column=1, sticky="w")
        self.legacy_mode_label.grid_remove()
        self.legacy_mode.grid_remove()
        self.export_serial_log = ttk.Button(fields, text="Export RS-232 diagnostic report…",
                                            command=self.export_legacy_report, state="disabled")
        self.export_serial_log.grid(row=6, column=0, columnspan=2, sticky="w", pady=8)
        options.columnconfigure(1, weight=1)
        self.meter_demo = tk.BooleanVar(value=False)
        scales = ttk.Frame(options)
        self.temp_scale = ttk.Combobox(scales, state="readonly", width=13, values=TEMP_SCALES)
        self.temp_scale.pack(side="left")
        ttk.Label(scales, text="Standby / bypass RF scale").pack(side="left", padx=(16, 6))
        self.standby_scale = ttk.Combobox(scales, state="readonly", width=8, values=STANDBY_SCALES)
        self.standby_scale.set(self.appearance.standby_scale)
        self.standby_scale.pack(side="left")
        self.standby_scale.bind("<<ComboboxSelected>>", self.change_display)
        self.temp_scale.set(self.appearance.temp_scale)
        self.temp_scale.bind("<<ComboboxSelected>>", self.change_display)
        self.rf_mode = ttk.Combobox(options, values=RF_MODES,
                                    state="readonly", width=26)
        self.rf_mode.set(self.appearance.rf_mode)
        self.rf_mode.bind("<<ComboboxSelected>>", self.change_display)
        self.motion = ttk.Combobox(options, values=tuple(FRAME_RATES), state="readonly", width=26)
        self.motion.set(self.appearance.motion)
        self.motion.bind("<<ComboboxSelected>>", self.change_display)
        self.return_time = ttk.Combobox(options, values=tuple(RETURN_TIMES), state="readonly", width=26)
        self.return_time.set(self.appearance.return_time)
        if not FRAME_RATES[self.appearance.motion]:
            self.return_time.configure(state="disabled")
        self.return_time.bind("<<ComboboxSelected>>", self.change_display)
        self.meter_layout = ttk.Combobox(options, values=METER_LAYOUTS,
                                         state="readonly", width=18)
        self.meter_layout.set(self.appearance.layout)
        self.meter_layout.bind("<<ComboboxSelected>>", self.change_meter_layout)
        for row, (label, widget) in enumerate((("Meter layout", self.meter_layout),
                                             ("Meter motion", self.motion),
                                             ("Return after TX", self.return_time),
                                             ("RF display mode", self.rf_mode),
                                             ("Temperature scale", scales))):
            ttk.Label(options, text=label).grid(row=row, column=0, sticky="w", padx=(0, 16), pady=4)
            widget.grid(row=row, column=1, sticky="w", pady=4)
        self.demo_button = ttk.Checkbutton(options, text="Preview meters (offline only)",
                                           variable=self.meter_demo, command=self.refresh_meters)
        self.demo_button.grid(row=5, column=0, sticky="w", padx=(0, 12), pady=5)
        preview = ttk.Frame(options)
        preview.grid(row=5, column=1, sticky="w")
        self.demo_model = ttk.Combobox(preview, values=tuple(LEVELS), state="readonly", width=14)
        self.demo_model.set(DEMO_STATUS[0])
        self.demo_model.pack(side="left")
        self.demo_level = ttk.Combobox(preview, state="readonly", width=7)
        self.demo_level.pack(side="left", padx=5)
        self.demo_drive = tk.BooleanVar(value=False)
        self.demo_drive_button = ttk.Checkbutton(preview, text="Standby", variable=self.demo_drive,
                                                command=self.refresh_meters)
        self.demo_drive_button.pack(side="left")
        self.set_demo_levels()
        self.demo_model.bind("<<ComboboxSelected>>", self.set_demo_levels)
        self.demo_level.bind("<<ComboboxSelected>>", self.refresh_meters)
        ttk.Button(options, text="Colours, background and needle drag…",
                   command=self.open_appearance).grid(row=6, column=0, columnspan=2, sticky="w", pady=4)
        lights = ttk.Frame(options)
        lights.grid(row=7, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(lights, text="Amplifier LCD").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.add_control(lights, "light_on", "Light on", "TButton", 0, 1)
        self.add_control(lights, "light_off", "Light off", "TButton", 0, 2)
        self.backlight_menu = ttk.Button(lights, text="Amp menu…", width=0,
                                         command=self.open_backlight_menu, state="disabled")
        self.backlight_menu.grid(row=0, column=3, padx=(10, 2), pady=2)
        self.backlight_note = ttk.Label(options, text="Connect in RX to control the amplifier LCD.",
                                        style="Small.TLabel", wraplength=640)
        self.backlight_note.grid(row=8, column=0, columnspan=2, sticky="w", pady=(2, 6))
        ttk.Label(options, text="AVG and sample peak use the last three seconds of TX telemetry. "
                  "PEP proxy is not measured RF PEP.", style="Small.TLabel",
                  wraplength=640).grid(row=9, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Label(options, text="Select the unit shown on the amplifier. As reported shows the raw number. "
                  "Original 1K-FA readings are always shown in °C.",
                  style="Small.TLabel", wraplength=640).grid(row=10, column=0, columnspan=2, sticky="w", pady=4)

        # Live page: only measurements and operator controls.
        self.front_panel = ttk.Frame(panel)
        self.front_panel.pack(fill="both", expand=True, pady=(4, 0))
        meter_tools = ttk.Frame(self.front_panel)
        meter_tools.pack(fill="x", pady=(0, 4))
        self.meter_status = ttk.Label(meter_tools, text="AMPLIFIER OFFLINE", style="Guide.TLabel")
        self.meter_status.pack(side="left")
        self.stats_label = ttk.Label(meter_tools, text="AVG —   •   Sample peak —")
        self.stats_label.pack(side="right")
        self.sink_temperatures = ttk.Label(meter_tools, text="", style="Small.TLabel")
        self.sink_temperatures.pack(side="left", padx=12)
        self.extra_temps = ()
        meter_grid = self.meter_grid = ttk.Frame(self.front_panel)
        meter_grid.pack(fill="both", expand=True)
        self.meters = []
        # Split the original upper-right SWR card horizontally. RF still
        # spans the first two columns and the full height of the SWR pair.
        for row, weight in ((0, 1), (1, 1), (2, 2)):
            meter_grid.rowconfigure(row, weight=weight, uniform="meter_row")
        for col in range(3):
            meter_grid.columnconfigure(col, weight=1, uniform="meter_col")
        # Reading order: RF, ATU, voltage, current, antenna, temperature.
        positions = ((0, 0, 2, 2), (1, 2, 1, 1), (2, 0, 1, 1),
                     (2, 1, 1, 1), (0, 2, 1, 1), (2, 2, 1, 1))
        for index, reading in enumerate(meter_readings(None)):
            r, c, span, rowspan = positions[index]
            meter = AnalogueMeter(meter_grid, reading, index=index, compact=index in (1,4))
            meter.set_appearance(self.appearance, self.wallpaper)
            meter.grid(row=r, column=c, columnspan=span, rowspan=rowspan, sticky="nsew", padx=3, pady=3)
            self.meters.append(meter)
        # Resizing one card can change the shared wallpaper crop on other cards.
        self.meter_grid.bind("<Configure>", self.redraw_wallpaper)
        # Tk 8.6 on Windows can retain pixels underneath the newly exposed
        # gaps between controls after a resize. Repaint the frames once idle.
        self.repaint = None
        self.chrome = (panel, bar, face, commands, self.front_panel, meter_tools, meter_grid)
        if panel.tk.call("tk", "windowingsystem") == "win32":
            panel.bind("<Configure>", self.resize_dashboard)
            # A spanning meter may get its final size after the panel's first
            # idle repaint. Refresh the exposed gaps again after that layout.
            for meter in self.meters:
                meter.bind("<Configure>", self.resize_dashboard, add="+")

        self.build_status_diagnostics()
        self.restore_wake(select=True)
        self.port_selection.trace_add("write", lambda *_: self.refresh_power_on())
        self.refresh_power_on()
        self.settings_tabs.bind("<<NotebookTabChanged>>", lambda _: self.update_status_diagnostics())
        self.refresh_meters()
        panel.bind("<Destroy>", self.shutdown)
        self.timer = panel.after(100, self.tick)

    def add_control(self, parent, action, label, style, row, col):
        button = ttk.Button(parent, text=label, style=style, width=0,
                            command=lambda a=action: self.request_control(a))
        parent.columnconfigure(col, weight=1, uniform="amp_key" if parent is self.command_panel else "")
        button.grid(row=row, column=col, sticky="ew", padx=2, pady=2)
        button.state(["disabled"])
        self.controls[action] = button

    def open_remote(self):
        # Lazy import avoids the dual engine importing its own Monitor module.
        if self.remote is None:
            from remote_single import SingleRemote
            self.remote = SingleRemote(self)
        self.remote.show()

    def open_menu(self):
        if self.menu is not None:
            self.menu.lift()
        elif (self.latest and self.latest[0] in ALARM_LOG_MODELS
              and "amp" in self.feeds and not self.pending and not self.legacy_streaming()):
            self.menu = AmpMenu(self)
            self.refresh_controls()

    def open_backlight_menu(self):
        # Only open the viewer. Never walk a series of SET keys blindly.
        if not self.latest or self.latest[2] != "RX" or self.pending or "amp" not in self.feeds:
            return
        self.close_settings()
        self.open_menu()
        if self.menu and self.latest[0] == "2K-FA":
            self.menu.feedback.configure(text="In Standby RX, use SET → DISPLAY to check the LCD backlight and contrast.")

    def open_settings(self, tab=None):
        if tab is not None:
            self.settings_tabs.select(tab)
        # Bind to a mapped owner, not the withdrawn intro window.
        owner = self.panel.winfo_toplevel()
        owner.update_idletasks()
        self.settings.transient(owner)
        self.settings.deiconify()
        self.settings.lift()
        self.settings.focus_set()
        self.update_status_diagnostics()

    def close_settings(self):
        if self.appearance_dialog is not None and self.appearance_dialog.winfo_exists():
            self.appearance_dialog.destroy()
        self.settings.withdraw()

    def scan(self):
        try:
            from serial.tools.list_ports import comports
            ports = [p.device for p in comports()]
        except (ImportError, OSError):
            ports = []
        self.port.configure(values=ports)

    def transport_changed(self, *_):
        lan = self.transport.get() == "SPE LAN-UNIT"
        self.connection_error.configure(text="")
        legacy = self.transport.get() == "Original 1K-FA RS-232"
        if legacy:
            self.legacy_mode_label.grid()
            self.legacy_mode.grid()
        else:
            self.legacy_mode_label.grid_remove()
            self.legacy_mode.grid_remove()
        if lan:
            self.port.grid_remove()
            self.address.grid()
            self.endpoint_label.configure(text="LAN-UNIT IPv4 address")
            self.connection_hint.configure(text="Enter the LAN-UNIT address from its System Info. "
                "Use a trusted local network or VPN. Close Settings and press Connect.")
            self.browser.grid()
        else:
            self.address.grid_remove()
            self.port.grid()
            serial_label, serial_hint = serial_field()
            self.endpoint_label.configure(text=serial_label)
            if self.transport.get() == "Original 1K-FA RS-232":
                self.connection_hint.configure(text="Original 1K-FA only: 9600 baud, 8N1. Use a data-only RS-232 cable with DTR (pin 4) disconnected. Turn the amplifier on manually. Auto listens first, then polls once if silent. Stream mode is read-only. Export a diagnostic report even if the connection fails.")
            else:
                self.connection_hint.configure(text=serial_hint)
            self.browser.grid_remove()
        self.refresh_vendor_buttons()
        self.refresh_power_on()

    def open_status_diagnostics(self):
        self.open_settings(self.diagnostics_tab)

    def build_status_diagnostics(self):
        body = self.diagnostics_tab
        self.status_capture_heading = ttk.Label(body, style="Guide.TLabel", anchor="w")
        self.status_capture_heading.pack(fill="x", pady=(0, 5))
        ttk.Label(body, text="Received status frames, not the stored alarm log. Capture is read-only.",
                  style="Small.TLabel").pack(fill="x", pady=(0, 8))
        pane = ttk.Frame(body)
        pane.pack(fill="both", expand=True)
        self.status_capture_text = tk.Text(pane, wrap="word", font=ui_font(10, mono=True),
                                           padx=8, pady=8, height=12, state="disabled",
                                           bg="#081722", fg="#A7EAF3", borderwidth=0)
        scroll = ttk.Scrollbar(pane, orient="vertical", command=self.status_capture_text.yview)
        self.status_capture_text.configure(yscrollcommand=scroll.set)
        self.status_capture_text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        footer = ttk.Frame(body)
        footer.pack(fill="x", pady=(10, 0))
        self.copy_status_button = ttk.Button(footer, text="Copy latest", command=self.copy_status_capture)
        self.copy_status_button.pack(side="left")
        self.export_status_button = ttk.Button(footer, text="Export status report…",
                                              command=self.export_status_report, style="Accent.TButton")
        self.export_status_button.pack(side="left", padx=8)
        self.status_view_state = None
        self.update_status_diagnostics()

    def close_status_diagnostics(self):
        self.close_settings()

    def update_status_diagnostics(self):
        if not hasattr(self, "status_capture_text") or not self.status_capture_text.winfo_exists():
            return
        history = self.status_history
        capture = history.latest() if history is not None else None
        active = "amp" in self.feeds
        legacy = bool(self.endpoint and self.endpoint.transport == "LEGACY")
        fresh = bool(capture and time.monotonic() - capture.monotonic <= 1.0)
        state = (history, capture.number if capture else None, active, legacy, fresh)
        if state == self.status_view_state:
            return
        self.status_view_state = state
        if legacy:
            heading = "Original 1K-FA — separate binary protocol"
            detail = ("Use App settings → Connection → Export RS-232 diagnostic report for raw legacy traffic.\n"
                      "Modern warning/alarm byte offsets do not apply.")
        elif capture:
            heading = f"{history.endpoint_label}  •  " + (
                "Latest received status" if active and fresh else
                "Last capture (waiting for fresh status)" if active else "Disconnected — last capture")
            detail = capture.details()
        else:
            heading = "Waiting for status" if active else "No modern status captured"
            detail = "Connect via USB / serial or the supported SPE LAN-UNIT to start a read-only capture."
        self.status_capture_heading.configure(text=heading)
        self.status_capture_text.configure(state="normal")
        self.status_capture_text.delete("1.0", "end")
        self.status_capture_text.insert("1.0", detail)
        self.status_capture_text.configure(state="disabled")
        for button in (self.copy_status_button, self.export_status_button):
            button.state(["!disabled"] if capture else ["disabled"])

    def copy_status_capture(self):
        capture = self.status_history.latest() if self.status_history is not None else None
        if capture is not None:
            self.settings.clipboard_clear()
            self.settings.clipboard_append(capture.details())

    def export_status_report(self):
        history = self.status_history
        if history is None or history.latest() is None:
            return
        path = filedialog.asksaveasfilename(parent=self.settings,
                    title="Save raw status diagnostic report",
                    initialfile=f"ExpertRF-v{VERSION}-Status.txt",
                    defaultextension=".txt", filetypes=[("Text report", "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as report:
                report.write(history.report())
        except OSError as exc:
            messagebox.showerror("Status diagnostic report", str(exc), parent=self.settings)
        else:
            messagebox.showinfo("Status diagnostic report", "Saved locally. Review the report before sharing.",
                                parent=self.settings)

    def export_legacy_report(self):
        if self.legacy_trace is None:
            return
        path = filedialog.asksaveasfilename(parent=self.settings,
                    title="Save RS-232 diagnostic report",
                    initialfile=f"ExpertRF-v{VERSION}-RS232.txt",
                    defaultextension=".txt", filetypes=[("Text report", "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as report:
                report.write(self.legacy_trace.report())
        except OSError as exc:
            messagebox.showerror("Diagnostic report", str(exc), parent=self.settings)
        else:
            messagebox.showinfo("Diagnostic report", "Report saved locally. Review it before sharing.", parent=self.settings)

    def refresh_vendor_buttons(self):
        available = (self.transport.get() == "SPE LAN-UNIT"
                     and "amp" not in self.feeds and not self.retired)
        self.browser.state(["!disabled"] if available else ["disabled"])
        for button in self.vendor_buttons:
            button.state(["!disabled"] if available else ["disabled"])

    def open_web(self):
        if "amp" in self.feeds or self.retired:
            messagebox.showinfo("LAN web panel", "Disconnect the monitor before using the SPE web panel.", parent=self.panel)
            return
        try:
            address = lan_address(self.address.get())
        except ValueError as exc:
            messagebox.showerror("LAN address", str(exc), parent=self.panel)
            return
        webbrowser.open(f"http://{address}/")

    def restore_wake(self, select=False):
        if self.feeds.get("amp") or self.retired or self.transport.get() != "USB / serial":
            return
        try:
            endpoint = self.wake_memory.resolve()
        except (ImportError,OSError,ValueError):
            endpoint = None
        if endpoint:
            if select or not self.port.get().strip():
                self.port.set(endpoint.address)
            if self.port.get().strip() == endpoint.address:
                self.wake_endpoint, self.wake_model = endpoint,self.wake_memory.model
            elif self.wake_model == self.wake_memory.model:
                self.wake_endpoint = self.wake_model = None
        elif self.wake_memory.identity:
            # A saved identity must never permit a pulse on a reused COM number.
            self.wake_endpoint = self.wake_model = None

    def can_wake(self):
        return bool(self.wake_endpoint and self.wake_endpoint.transport == "USB"
                    and self.wake_model in USB_WAKE_MODELS
                    and not self.retired and "amp" not in self.feeds
                    and (not getattr(self, "connection_guard", None) or not self.connection_guard(self.wake_endpoint))
                    and self.transport.get() == "USB / serial"
                    and self.port.get().strip() == self.wake_endpoint.address)

    def refresh_power_on(self):
        self.ui_updates.enabled(self.power_on, self.can_wake())

    def request_power_on(self):
        self.restore_wake()
        if not self.can_wake():
            return
        endpoint, model = self.wake_endpoint, self.wake_model
        experimental = ("\n\nTaurus: USB power is documented by SPE, but this wake pulse is experimental on Taurus hardware."
                        if model in USB_WAKE_EXPERIMENTAL_MODELS else "")
        if not messagebox.askyesno("SPE USB power on",
                f"Wake the previously identified {model} on {endpoint.address}? Confirm this is still the amplifier's own USB port, "
                "the rear mains switch is ON and the front panel is OFF. Disable RF drive and PTT. "
                "One wake pulse will be sent; it is never retried automatically." + experimental,
                parent=self.panel, default="no"):
            return
        if not self.can_wake() or self.wake_endpoint != endpoint or self.wake_model != model:
            return
        # Recheck stable USB identity on the worker immediately before every
        # open, including verification after the pulse.
        identity=self.wake_memory.identity
        if identity and self.wake_memory.model==model:
            def checked_open(request):
                current=self.wake_memory.resolve()
                if current != request or self.wake_memory.identity != identity:
                    raise ValueError("Remembered USB amplifier is absent or changed")
                return open_endpoint(request)
            self.begin_connection(endpoint,wake_model=model,endpoint_opener=checked_open)
        else:
            self.begin_connection(endpoint, wake_model=model)

    def start_feed(self, key, endpoint=None, wake_model=None, endpoint_opener=None):
        # At most one pending key and one LCD read.
        stop, events, commands = threading.Event(), queue.SimpleQueue(), queue.Queue(maxsize=2)
        lights = queue.SimpleQueue()
        screens = queue.Queue(1) if key == "amp" else None
        trace = None
        if key == "amp":
            self.status_history = (StatusHistory(endpoint.label)
                                   if endpoint and endpoint.transport in ("USB", "LAN") else None)
            trace = self.status_history
        worker = threading.Thread(target=poll, args=(stop, events, endpoint, commands, lights, trace, wake_model, endpoint_opener, screens), daemon=True)
        self.feeds[key] = {"stop": stop, "events": events, "commands": commands,
                           "lights": lights, "screens": screens, "lcd": None, "stamp": time.monotonic(), "thread": worker,
                           "established": False, "wake": wake_model is not None}
        worker.start()

    def stop_feed(self, key):
        feed = self.feeds.pop(key, None)
        if feed:
            feed["stop"].set()
            if key == "amp":
                self.retired.append(feed["thread"])

    def disconnected(self, message):
        if getattr(self,"remote",None) and hasattr(self.remote,"on_disconnect"):
            self.remote.on_disconnect(message)
        self.tune_lit = False
        self.stop_feed("amp")
        if self.menu is not None:
            self.menu.close()
        self.endpoint = None
        if message.startswith("Unexpected amplifier model after USB wake"):
            try: self.wake_memory.clear()
            except OSError: pass
            self.wake_endpoint = None
            self.wake_model = None
        self.pending = None
        self.backlight_result = ""
        self.transport.configure(state="readonly")
        self.legacy_mode.configure(state="readonly")
        self.port.configure(state="normal")
        self.address.configure(state="normal")
        self.connect.configure(text="Connect")
        self.refresh_vendor_buttons()
        self.display(None, message)
        if message.startswith("Command outcome uncertain"):
            self.ui_updates.configure(self.backlight_note, text=message + " • reconnect to check status", foreground="#FFB84D")
        if message.startswith("Power-off acknowledged") and self.wake_endpoint is not None:
            self.status.configure(text="Power-off acknowledged • Power on available when port closes")
            self.control_note.configure(text=f"Use USB Power on to wake the previously identified {self.wake_model}.")
        else:
            self.control_note.configure(text="Controls disabled • reconnect to obtain fresh status.")
        self.refresh_power_on()

    def toggle_port(self):
        if "amp" in self.feeds:
            if getattr(self,"remote",None) and hasattr(self.remote,"suspend"):
                self.remote.suspend()
            self.disconnected("Offline")
            return
        if self.retired:
            self.status.configure(text="Waiting for the previous connection to close…")
            return
        try:
            if self.transport.get() == "SPE LAN-UNIT":
                endpoint = Endpoint("LAN", lan_address(self.address.get()))
            else:
                device = self.port.get().strip()
                if not device:
                    raise ValueError("Select a USB / serial port first")
                legacy = self.transport.get() == "Original 1K-FA RS-232"
                if legacy and not messagebox.askyesno("Original 1K-FA • experimental",
                        "Confirm the connected amplifier is an original 1K-FA, manually powered on and in Standby RX. "
                        "Use a data-only RS-232 cable with its DTR (pin 4) disconnected. DTR can control power. "
                        "Some serial adapters assert it when opened. Close Expert Console first.\n\n"
                        "Connect for monitoring and limited basic controls?", parent=self.panel, default="no"):
                    return
                if legacy:
                    mode = self.legacy_mode.get()
                    self.legacy_trace = LegacyTrace(device, mode)
                    self.export_serial_log.configure(state="normal")
                    endpoint = Endpoint("LEGACY", device, mode, self.legacy_trace)
                else:
                    endpoint = Endpoint("USB", device)
        except ValueError as exc:
            self.status.configure(text="Connection setup required")
            self.connection_error.configure(text=str(exc))
            self.open_settings(self.connection_tab)
            return
        if getattr(self,"remote",None) and hasattr(self.remote,"resume_local"):
            self.remote.resume_local(endpoint)
        self.begin_connection(endpoint)

    def begin_connection(self, endpoint, wake_model=None, endpoint_opener=None):
        guard = getattr(self, "connection_guard", None)
        if guard and (reason := guard(endpoint)):
            self.connection_error.configure(text=reason)
            self.status.configure(text="Connection unavailable")
            self.refresh_power_on()
            return
        self.connection_error.configure(text="")
        self.meter_demo.set(False)
        if endpoint != self.wake_endpoint:
            self.wake_endpoint = None
            self.wake_model = None
        self.wake_recorded = None
        self.endpoint = endpoint
        self.pending = "power_on" if wake_model else None
        if endpoint_opener:
            self.start_feed("amp",endpoint,wake_model=wake_model,endpoint_opener=endpoint_opener)
        elif wake_model:
            self.start_feed("amp", endpoint, wake_model=wake_model)
        else:
            self.start_feed("amp", endpoint)
        self.connect.configure(text="Disconnect")
        self.transport.configure(state="disabled")
        self.legacy_mode.configure(state="disabled")
        self.port.configure(state="disabled")
        self.address.configure(state="disabled")
        self.browser.state(["disabled"])
        self.refresh_vendor_buttons()
        self.display(None, f"Waking {wake_model}…" if wake_model else "Connecting…")
        self.control_note.configure(text="Power-on requested • waiting for verified status" if wake_model else "Connecting… controls disabled")
        self.refresh_power_on()

    def legacy_streaming(self):
        return bool(self.endpoint and self.endpoint.trace is not None and self.endpoint.trace.streaming)

    def refresh_controls(self):
        ready = "amp" in self.feeds and not self.pending and self.latest is not None and not self.legacy_streaming()
        if not self.latest:
            hint = ""
        elif self.tune_lit:
            hint = "●  TUNE light ON"
        elif self.pending:
            hint = "Waiting for amp"
        else:
            reason = self.auto_tune_reason()
            if reason:
                hint = "TUNE • " + reason
            else:
                hint = "TUNE ready"
        self.ui_updates.configure(self.tune_hint, text=hint, foreground="#4DD87A" if hint == "TUNE ready" else "#FFB84D")
        restricted = bool(self.latest and self.latest[0] in (LEGACY_MODEL, "1.0K-Taurus", UNVERIFIED_TAURUS))
        self.ui_updates.enabled(self.menu_button, ready and self.latest[0] in ALARM_LOG_MODELS)
        self.ui_updates.enabled(self.backlight_menu, ready and not restricted and self.latest[2] == "RX")
        if not self.latest or "amp" not in self.feeds:
            light = "Connect in RX to control the amplifier LCD."
        elif restricted:
            light = "LCD and TUNE controls require model-specific hardware validation."
        elif self.latest[2] != "RX":
            light = "Return to RX to control the amplifier LCD."
        elif self.pending in BACKLIGHT_KEYS:
            light = "Requesting LCD " + ("ON…" if self.pending == "light_on" else "OFF…")
        elif self.pending:
            light = "Waiting for the amplifier…"
        else:
            light = self.backlight_result or "Ready to control the amplifier LCD."
            if self.latest[0] == "2K-FA":
                light += "  Brightness and contrast • Amp menu → SET → DISPLAY"
        self.ui_updates.configure(self.backlight_note, text=light, foreground="#FFB84D" if "unconfirmed" in light else "#A7EAF3")
        for action, button in self.controls.items():
            if action == "tune":
                self.ui_updates.configure(button, text="TUNE • ON" if self.tune_lit else "TUNE")
                # One click requests one physical key; the worker rechecks state.
                enabled = ready and not self.auto_tune_reason()
            else:
                enabled = (ready and (self.menu is None or action in MENU_INDEPENDENT)
                           and control_allowed(action, self.latest))
            self.ui_updates.enabled(button, enabled)

    def auto_tune_reason(self):
        reason = tune_block_reason(self.latest)
        menu = self.menu
        if (not reason and menu is not None and not menu.physical.get()
                and menu.last_frame is not None and time.monotonic()-menu.last_frame <= 1
                and setup_display(menu.screen)):
            return "Exit SET on the amp first"
        return reason

    def auto_tune(self):
        session = self.feeds.get("amp")
        if session is None or self.pending or self.legacy_streaming() or self.auto_tune_reason():
            return
        expected, menu = self.latest, self.menu
        return self.queue_control("tune", session, expected, menu)

    def request_control(self, action, menu=None):
        if action == "tune":
            return self.auto_tune()
        if self.legacy_streaming() or self.pending or not control_allowed(action, self.latest) or "amp" not in self.feeds:
            return
        if self.menu is not menu and action not in MENU_INDEPENDENT:
            return
        session = self.feeds["amp"]
        expected = self.latest
        if action == "clear_alarm_log":
            if menu is None or not menu.can_clear_alarm_log():
                return
            if not messagebox.askyesno("Clear alarm log",
                    f"Erase the stored {expected[0]} alarm history? This cannot be undone.\n\n"
                    "This is the TUNE + OPERATE history-clear action, not a reset of active warnings or protection. "
                    "The SWR warning may remain until restart.", parent=menu, default="no"):
                return
            if (self.feeds.get("amp") is not session or self.menu is not menu
                    or not menu.can_clear_alarm_log()):
                return
        if action == "atu_bypass":
            if menu is None or not menu.can_bypass():
                return
            page = menu.screen
            question = ("Confirm the amp is on SET → ANTENNA and the correct slot is highlighted.\n\n"
                        "TUNE toggles the b marker for that slot. Keep the internal ATU bypassed "
                        "if you use an external tuner.\n\nSend one TUNE key?")
            if not messagebox.askyesno("TUNE • antenna bypass", question, parent=menu, default="no"):
                return
            if (self.feeds.get("amp") is not session or self.menu is not menu or not self.latest
                    or tune_context(self.latest) != tune_context(expected)
                    or (menu and (not menu.can_bypass() or menu.screen != page))):
                if self.feeds.get("amp") is session:
                    target = menu.feedback if menu is not None and self.menu is menu else self.control_note
                    target.configure(text="Tuning selection changed • no key sent")
                return
        if action == "operate":
            prompt = ("Confirm the connected amplifier, antenna and radio are ready. "
                      "This enables amplification when the radio transmits.")
            if expected[-1] == "S / N":
                prompt += ("\n\nThe amplifier reports an antenna SWR warning but no alarm. "
                           "Verify the correct antenna and acceptable SWR before proceeding.")
            if not messagebox.askyesno("Enter operate mode", prompt, parent=self.panel):
                return
            if (self.feeds.get("amp") is not session or not self.latest
                    or tune_context(self.latest) != tune_context(expected)):
                self.control_note.configure(text="Amplifier selection changed • no key sent")
                return
        if action in ("inductance_down", "inductance_up", "capacitance_down", "capacitance_up"):
            if not messagebox.askyesno("Manual ATU key",
                "Confirm the amplifier is in the appropriate manual ATU adjustment context. "
                "This sends one front-panel key, not an automatic tune.", parent=self.panel):
                return
        if action == "power_off":
            prompt = (f"Switch off the amplifier? After the connection closes, USB Power on is available for this identified {self.wake_model}."
                      if self.endpoint == self.wake_endpoint and self.wake_model in USB_WAKE_MODELS else
                      "Switch off the amplifier? The connection may close; use the physical power button to restart.")
            if not messagebox.askyesno("Power off amplifier", prompt, parent=self.panel):
                return
        # The dialog runs Tk events. Recheck the session and recent state.
        if self.pending or self.feeds.get("amp") is not session or not control_allowed(action, self.latest):
            return
        return self.queue_control(action, session, expected, menu)

    def queue_control(self, action, session, expected, menu, physical=False):
        try:
            session["commands"].put_nowait((action, time.monotonic()+2.0,
                                             menu.cancelled if menu else None, expected, physical))
        except queue.Full:
            return
        self.pending = action
        if menu is not None and action == "tune":
            menu.feedback.configure(text="Waiting for TUNE acknowledgement…")
        self.control_note.configure(text="Waiting for acknowledgment…")
        self.refresh_controls()
        return True

    def resize_dashboard(self, *_):
        if self.repaint is None:
            self.repaint = self.panel.after_idle(self.repaint_dashboard)

    def repaint_dashboard(self):
        self.repaint = None
        for frame in self.chrome:
            frame.event_generate("<Expose>")

    def redraw_wallpaper(self, *_):
        if self.wallpaper.source is not None:
            for meter in self.meters:
                meter.queue_redraw()

    def change_meter_layout(self, *_):
        self.appearance.layout = self.meter_layout.get()
        self.apply_appearance()

    def open_appearance(self):
        if self.appearance_dialog is not None and self.appearance_dialog.winfo_exists():
            self.appearance_dialog.lift()
            return
        self.appearance_dialog = AppearanceDialog(self.settings, self.appearance, self.wallpaper, self.apply_appearance)

    def apply_appearance(self):
        self.meter_layout.set(self.appearance.layout)
        self.standby_scale.set(self.appearance.standby_scale)
        for meter in self.meters:
            meter.set_appearance(self.appearance, self.wallpaper)
        self.change_display()

    def change_display(self, *_):
        self.appearance.motion = self.motion.get()
        self.appearance.return_time = self.return_time.get()
        self.return_time.configure(state="readonly" if FRAME_RATES[self.appearance.motion] else "disabled")
        self.appearance.rf_mode = self.rf_mode.get()
        self.appearance.temp_scale = self.temp_scale.get()
        self.appearance.standby_scale = self.standby_scale.get()
        self.refresh_meters()
        try:
            save_appearance(self.appearance)
        except OSError:
            self.control_note.configure(text="Appearance applied • preferences could not be saved")

    def animate(self):
        self.animation = None
        now = time.perf_counter()
        moving = False
        for meter in self.meters:
            if meter.advance(now):
                moving = True
        fps = FRAME_RATES[self.appearance.motion]
        if moving and fps:
            # Schedule by absolute time so render time and Windows timer
            # rounding don't get added to every frame.
            self.next_frame = max(self.next_frame + 1/fps, now)
            self.schedule_frame()

    def schedule_frame(self):
        delay = max(1, int((self.next_frame-time.perf_counter()) * 1000))
        self.animation = self.panel.after(delay, self.animate)

    def set_demo_levels(self, event=None):
        model = self.demo_model.get()
        self.demo_codes = {label: code for code, label in level_labels(model).items()}
        self.demo_level.configure(values=tuple(self.demo_codes))
        self.demo_level.current(len(self.demo_codes)-1)
        if event is not None:
            self.refresh_meters()

    def refresh_meters(self, *_, readings=None):
        now = time.monotonic()
        connected = "amp" in self.feeds or self.endpoint is not None
        if connected or self.latest:
            if self.meter_demo.get():
                self.meter_demo.set(False)
        self.ui_updates.enabled(self.demo_button, not (connected or self.latest))
        demo = self.meter_demo.get() and not connected and self.latest is None
        self.ui_updates.enabled(self.demo_model, demo)
        self.ui_updates.enabled(self.demo_drive_button, demo)
        self.ui_updates.enabled(self.demo_level, demo and not self.demo_drive.get())
        source = self.latest
        if demo:
            if self.demo_start is None:
                self.demo_start = now
            # Offline preview stays out of the live sample history and controls.
            wave = math.sin((now-self.demo_start)*2.4)
            source = list(DEMO_STATUS)
            source[0], source[5] = self.demo_model.get(), self.demo_codes[self.demo_level.get()]
            if self.demo_drive.get():
                source[1] = "Standby"
            face = power_face(source, self.appearance.standby_scale)
            # Switching drive scales must not change the simulated exciter.
            watts = 40 + 24*wave if face.drive else face.watts * (.49 + .22*wave)
            source[4] = str(round(watts))
            source[10] = 1.28+.18*wave
            source[11] = 1.55+.25*wave
            voltage = {"LOW": 32, "HALF": 30, "MID": 38, "FULL": 44, "MAX": 48}[face.level]
            if source[0] == "2K-FA":
                voltage = {"L": 30, "M": 35, "H": 48}[source[5]]
            temp = 42+5*wave
            if self.temp_scale.get() == "°F" and source[0] != LEGACY_MODEL:
                temp = temp*1.8 + 32
            current = float(source[4]) / (voltage*.65)
            source[12:15] = (None, None, temp) if face.drive else (voltage+wave, current, temp)
            self.demo_due = now + POLL_INTERVAL
        else:
            self.demo_start = self.demo_due = None
        if demo:
            scale_name = "STANDBY" if face.drive else face.level
            caption = f"DEMO • {source[0]}  /  {scale_name}  /  0–{face.watts} W"
            color = "#FFB84D"
        elif source:
            caption = f"{source[0]}  /  {source[1]}  /  {source[2]}"
            color = "#FF4D4D" if source[2] == "TX" else "#4DD87A"
        else:
            caption, color = ("WAITING FOR STATUS" if connected else "AMPLIFIER OFFLINE"), "#8EA8C0"
        self.ui_updates.configure(self.meter_status, text=caption, foreground=color)
        extra = ""
        if source and source[0] == "2K-FA" and self.extra_temps and not demo:
            unit = temperature_face(source[0], self.temp_scale.get())[1]
            low, combiner = (f"{int(v)}{unit}" if v.isdecimal() else "—" for v in self.extra_temps)
            extra = f"Lower sink {low}   •   Combiner {combiner}"
        self.ui_updates.configure(self.sink_temperatures, text=extra)
        if demo or readings is None:
            readings = meter_readings(source, self.temp_scale.get(), standby_scale=self.appearance.standby_scale)
        readings = list(readings)
        if demo:
            avg, peak = (40, 65) if face.drive else (round(face.watts*.45), round(face.watts*.72))
            peaks = [peak, 1.48, voltage+1, peak/(voltage*.65), 1.88, temp+2]
        else:
            avg, peak = self.samples.values(now)
            peaks = self.samples.peaks(now)
        self.ui_updates.configure(self.stats_label, text=(f"AVG {avg:,.0f} W  •  Sample peak {peak:,.0f} W"
                                         if avg is not None and peak is not None else "AVG —   •   Sample peak —"))
        mode = self.rf_mode.get()
        if source and source[2]=="TX" and mode!="Instant":
            selected = avg if mode.startswith("AVG") else peak
            title = "RF OUTPUT • AVG" if mode.startswith("AVG") else "RF OUTPUT • PEP PROXY"
            readings[0] = rf_reading(source, selected, title, "No samples",
                                     standby_scale=self.appearance.standby_scale)
        fps = FRAME_RATES[self.appearance.motion]
        duration = RETURN_TIMES[self.appearance.return_time]
        previous = self.motion_context
        context = (demo, tuple(source[:3]), source[15], self.temp_scale.get(), mode, duration, source[3], source[5]) if source else None
        smooth = bool(fps and source and source[15] == "N / N" and context == previous)
        # Only a genuine TX → RX transition starts the return. Repeated RX
        # frames keep it running. A new TX, alarm or disconnect cancels it.
        dropping = (fps and source and previous and not demo and not previous[0]
                    and source[0] == previous[1][0] and source[15] == previous[2] == "N / N"
                    and previous[1][2] == "TX" and source[2] == "RX")
        self.motion_context = context
        clock = time.perf_counter()
        for i, (meter, reading) in enumerate(zip(self.meters, readings)):
            drag = peaks[i] if self.appearance.show_trail else None
            meter.set_reading(reading, drag if reading.value is not None else None,
                              animate=smooth, now=clock,
                              return_seconds=duration if dropping and i < len(readings)-1 else 0)
        if not any(meter.motion for meter in self.meters):
            if self.animation is not None:
                self.panel.after_cancel(self.animation)
                self.animation = None
        elif self.animation is None:
            self.next_frame = clock + 1/fps
            self.schedule_frame()

    def display(self, data, error, observed_at=None):
        stamp = time.monotonic() if observed_at is None else observed_at
        readings = meter_readings(data, self.temp_scale.get(), standby_scale=self.appearance.standby_scale)
        self.samples.add(data, readings, stamp)
        self.latest = data
        self.extra_temps = ()
        if data and data[0] == "2K-FA" and observed_at is not None and self.status_history:
            capture = self.status_history.capture_at(stamp, data)
            self.extra_temps = display_status(data, capture, stamp)[16:18]
        if data is not None and self.endpoint is not None and "amp" in self.feeds:
            eligible = self.endpoint.transport == "USB" and data[0] in USB_WAKE_MODELS
            self.wake_endpoint = self.endpoint if eligible else None
            self.wake_model = data[0] if eligible else None
            if eligible and self.wake_recorded != (self.endpoint,data[0]):
                self.wake_recorded = (self.endpoint,data[0])
                try: self.wake_memory.remember(self.endpoint,data[0])
                except (ImportError,OSError,ValueError): pass
        self.refresh_power_on()
        connected_label = "Connected • legacy stream (monitor only)" if self.legacy_streaming() else "Connected"
        if self.endpoint and self.endpoint.trace is not None and self.endpoint.trace.protocol_family:
            connected_label += " • " + self.endpoint.trace.protocol_family
        self.status.configure(text=error or (connected_label if self.endpoint else "Offline"))
        self.refresh_controls()
        self.refresh_meters(readings=readings)
        legacy = bool(data and data[0] == LEGACY_MODEL)
        face = power_face(data, self.appearance.standby_scale)
        self.ui_updates.configure(self.readout_titles[4], text="DRIVE W" if face.drive else "OUT W")
        self.ui_updates.configure(self.readout_titles[10], text="SWR (STBY)" if legacy else "ATU SWR")
        self.ui_updates.configure(self.readout_titles[14], text="TEMP °C" if legacy else "TEMP")
        for i, label in self.values.items():
            val = data[i] if data else EMPTY
            if i == 10 and data:
                val = self.meters[1].reading.readout
            if i == 5 and data:
                val = face.level
            if i == 7 and panel_tune_case(data):
                val += "t"
            color = "#00B4D8"
            if i == 2 and data:
                color = "#FF4D4D" if val == "TX" else "#4DD87A"
            if i == 15 and data and val != "N / N":
                color = "#FFB84D"
            self.ui_updates.configure(label, text=val, foreground=color)
        w, wd, a, ad = meanings(data)
        self.ui_updates.configure(self.warning_description, text=f"Warning: {wd} ({w})" if data else "Warning: —",
                                           foreground="#FFB84D" if data and w != "N" else "#A7EAF3")
        self.ui_updates.configure(self.alarm_description, text=f"Alarm: {ad} ({a})" if data else "Alarm: —",
                                         foreground="#FF4D4D" if data and a != "N" else "#A7EAF3")

    def tick(self):
        if not self.feeds.get("amp") and not self.retired and time.monotonic() >= self.wake_scan_at:
            self.wake_scan_at = time.monotonic()+2.
            self.restore_wake()
            self.refresh_power_on()
        if self.retired:
            self.retired = [worker for worker in self.retired if worker.is_alive()]
            self.refresh_vendor_buttons()
            self.refresh_power_on()
        for key, feed in list(self.feeds.items()):
            result = None
            while not feed["events"].empty():
                if key == "amp" and result is not None and result[1] is not None:
                    settings = getattr(self, "appearance", None)
                    gauges = meter_readings(result[1], self.temp_scale.get(),
                                            standby_scale=getattr(settings, "standby_scale", "Auto"))
                    self.samples.add(result[1], gauges, result[0])
                result = feed["events"].get()
                if result[3] and key == "amp":
                    if isinstance(result[3],tuple):
                        op,ok = result[3]
                        op.outcomes["A"] = (ok,result[1])
                        if hasattr(op,"note"): op.note=result[2]
                    action, self.pending = self.pending, None
                    self.control_note.configure(text=result[2])
                    if action in BACKLIGHT_KEYS:
                        self.backlight_result = result[2]
                    elif self.menu is not None and result[1] is not None:
                        self.menu.completed(result[2])
            if key == "amp":
                if feed.get("screens") is not None:
                    try: feed["lcd"]=feed["screens"].get_nowait()
                    except queue.Empty: pass
                while not feed["lights"].empty():
                    self.tune_lit, note = feed["lights"].get_nowait()
                    if note:
                        self.control_note.configure(text=note)
                        if self.menu is not None:
                            self.menu.feedback.configure(text=note)
                    self.refresh_controls()
            if result:
                stamp, data, error, command_result = result
                if (key == "amp" and data is None and error.startswith(LEGACY_RECOVERING)
                        and self.endpoint and self.endpoint.transport == "LEGACY"):
                    # Keep the last-success timestamp: recovery is bounded,
                    # and stale telemetry must not authorise a new command.
                    self.display(None, error, stamp)
                    continue
                feed["stamp"] = stamp if data is not None else None
                if data is not None:
                    feed["established"] = True
                if key == "amp" and data is None:
                    if self.endpoint and self.endpoint.transport == "LEGACY":
                        self.connection_error.configure(text=error + " • Export the RS-232 diagnostic report.")
                    self.disconnected(error)
                    continue
                if command_result:
                    error = ""
                elif key == "amp" and self.control_note.cget("text").startswith(("Connect for controls", "Controls disabled", "Connecting")):
                    self.control_note.configure(text="Legacy stream: monitoring only • export an RS-232 diagnostic report."
                                                if self.legacy_streaming() else
                                                "Amp menu opens SET and navigation keys in RX, including during an alarm.")
            elif feed["stamp"] and time.monotonic()-feed["stamp"] > (
                    STARTUP_TIMEOUT if key == "amp" and self.endpoint and self.endpoint.transport == "LEGACY"
                    and not feed.get("established") else SESSION_WATCHDOG_TIMEOUT
                    if key == "amp" and self.endpoint and self.endpoint.transport == "LEGACY" else
                    USB_WAKE_TIMEOUT + 5 if key == "amp" and feed.get("wake") and not feed.get("established") else 3):
                if key == "amp":
                    if self.endpoint and self.endpoint.trace is not None:
                        self.endpoint.trace.record("ERROR", "Status lost • reconnect manually")
                        self.connection_error.configure(text="Status lost • Export the RS-232 diagnostic report.")
                    self.disconnected("Status lost • reconnect manually")
                    continue
                data, error = None, "Stale radio signal"
                feed["stamp"] = None
            elif key == "amp" and not feed["thread"].is_alive():
                self.disconnected("Connection closed")
                continue
            elif (key == "amp" and self.endpoint and self.endpoint.transport == "LEGACY"
                  and self.latest is not None and feed.get("established") and feed["stamp"]
                  and time.monotonic()-feed["stamp"] > STALE_STATUS_TIMEOUT):
                # Longer transaction watchdog, not longer permission to use
                # obsolete power, alarm or mode information.
                self.display(None, "Waiting for fresh legacy status…")
                continue
            else:
                continue
            if key == "amp":
                self.display(data, error, stamp)
        if self.menu is not None:
            self.menu.update_panel()
        if getattr(self,"remote",None) is not None:
            self.remote.tick()
        if (hasattr(self, "diagnostics_tab") and self.settings.state() != "withdrawn"
                and self.settings_tabs.select() == str(self.diagnostics_tab)):
            self.update_status_diagnostics()
        if self.demo_due is not None and time.monotonic() >= self.demo_due:
            self.refresh_meters()
        self.timer = self.panel.after(25 if self.feeds or self.demo_due is not None else 100, self.tick)

    def shutdown(self, event):
        if event.widget == self.panel:
            if self.remote is not None:
                self.remote.stop()
            if self.repaint is not None:
                self.panel.after_cancel(self.repaint)
            if self.animation is not None:
                self.panel.after_cancel(self.animation)
            if hasattr(self, "timer"):
                self.panel.after_cancel(self.timer)
            for feed in self.feeds.values():
                feed["stop"].set()

