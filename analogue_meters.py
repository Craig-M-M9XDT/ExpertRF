"""Original FCC-themed analogue readouts; presentation only.

Every reading comes from an existing status field. Scales are display ranges,
not transmitter limits, warning thresholds, or amplifier control settings.
"""
from dataclasses import dataclass
import math
import tkinter as tk
from platform_ui import ui_font
from meter_appearance import COLOUR_SLOTS, mix, high_contrast
from meter_surface import render_surface, draw_scale, dial_point, BACKGROUND


PANEL = "#142131"
EDGE = "#304050"
DIAL = "#1A2A3A"
MUTED = "#8EA8C0"
TEXT = "#C8D8E8"
CYAN = "#00B4D8"
AMBER = "#FFB84D"
GREEN = "#4DD87A"
RED = "#FF4D4D"


def rag_color(fraction):
    """Decorative RF scale colours, not alarm or protection thresholds."""
    fraction = max(0.0, min(1.0, fraction))
    if fraction <= .6:
        return mix(GREEN, AMBER, fraction/.6)
    return mix(AMBER, RED, (fraction-.6)/.4)


@dataclass(frozen=True)
class MeterReading:
    title: str
    ticks: tuple
    value: float | None
    readout: str
    note: str = ""


def number(value):
    """A missing or invalid reading must never turn into a zero."""
    try:
        value = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def scaled_fraction(value, low, high):
    if value is None:
        return None
    return max(0.0, min(1.0, (value - low) / (high - low)))


def make_reading(title, ticks, value, unit="", decimals=0, *, missing="No reading", minimum=0):
    value = number(value)
    if value is None or (minimum is not None and value < minimum):
        return MeterReading(title, ticks, None, "—", missing)
    suffix = f" {unit}" if unit else ""
    note = "Outside scale" if value < ticks[0] or value > ticks[-1] else ""
    return MeterReading(title, ticks, value, f"{value:.{decimals}f}{suffix}", note)


RF_SCALES_2K = {
    "L": (0, 150, 300, 450, 600),
    "M": (0, 300, 600, 900, 1200),
    "H": (0, 600, 1200, 1800, 2400),
}


def rf_reading(status, watts, title="RF OUTPUT", missing="No reading"):
    """Choose the face from the reported power level, independently of RF mode."""
    model = status[0] if status else ""
    if model == "1K-FA":
        if status[1] == "Standby":
            return make_reading(title.replace("OUTPUT", "DRIVE"), (0,50,100,150,200),
                                watts, "W", 1, missing=missing)
        maximum = 1200 if status[5] == "H" else 600
        return make_reading(title, tuple(maximum*i//4 for i in range(5)),
                            watts, "W", 1, missing=missing)
    if model in ("1.0K-Taurus", "1.0K-Taurus?"):
        return make_reading(title, (0,250,500,750,1000), watts, "W", missing=missing)
    if model == "2K-FA" and status[5] in RF_SCALES_2K:
        return make_reading(title, RF_SCALES_2K[status[5]], watts, "W", missing=missing)
    ticks = (0, .5, 1, 1.5) if model in ("1.3K-FA", "1.5K-FA", "1.5K-Taurus") else (0, .5, 1, 1.5, 2)
    value = number(watts)
    return make_reading(title, ticks, value/1000 if value is not None else None, "kW", 3, missing=missing)


def meter_readings(status, temperature_scale="As reported"):
    """Convert telemetry fields to display values without changing the data."""
    tx = bool(status and status[2] == "TX")
    unavailable = "Offline" if not status else "No reading"
    no_rf = unavailable if not status or tx else "RX • no RF reading"
    if temperature_scale == "°C":
        temp_ticks, temp_unit = (0, 25, 50, 75, 100), "°C"
    elif temperature_scale == "°F":
        temp_ticks, temp_unit = (0, 50, 100, 150, 200, 250), "°F"
    else:
        temp_ticks, temp_unit = (0, 50, 100, 150, 200), "°"
    legacy = bool(status and status[0] == "1K-FA")
    if legacy:
        temp_ticks, temp_unit = (0,25,50,75,100), "°C"
    temperature = status[14] if status else None
    voltage = number(status[12]) if status else None
    current = number(status[13]) if status else None
    # The documented protocol can report zero PA voltage/current during RX.
    # Suppress these placeholders to distinguish them from live measurements.
    if status and not tx:
        voltage = voltage if voltage else None
        current = current if current else None
    return (
        rf_reading(status, status[4] if status else None, missing=unavailable),
        make_reading("SWR (STANDBY)" if legacy else "ATU SWR", (1, 2, 3, 4, 5), status[10] if tx else None,
                     "", 2, missing=no_rf, minimum=1),
        make_reading("PA VOLTAGE", (0, 15, 30, 45, 60), voltage,
                     "V", 1, missing=no_rf),
        make_reading("PA CURRENT", (0, 25, 50, 75, 100), current,
                     "A", 1, missing=no_rf),
        # Legacy field 11 is RF gain, never antenna SWR.
        make_reading("ANTENNA SWR", (1, 2, 3, 4, 5), status[11] if tx and not legacy else None,
                     "", 2, missing="Not reported by original 1K-FA" if legacy else no_rf, minimum=1),
        make_reading("TEMPERATURE", temp_ticks, temperature, temp_unit,
                     0, missing=unavailable, minimum=None),
    )


# Disconnected preview only. This sequence is passed to meters, never the
# amplifier session, the control state or the firmware segment lookup.
DEMO_STATUS = ("1.3K-FA", "Operate", "TX", "04", "845", "M", "1", "2", "A", "Enabled",
               "1.28", "1.55", "48.1", "27.6", "42", "N / N")


class AnalogueMeter(tk.Canvas):
    """Lightweight vector meter that scales with its parent frame."""

    def __init__(self, parent, reading, index=0, compact=False):
        super().__init__(parent, width=270, height=85 if compact else 170, background=BACKGROUND,
                         highlightthickness=0, borderwidth=0)
        self.reading = reading
        self.index = index
        self.compact = compact
        self.position = self._fraction(reading)
        self.motion = None
        self.peak = None
        self.accent, self.drag_color, self.face = CYAN, AMBER, PANEL
        self.layout = "Analogue"
        self.wallpaper = None
        self.image_strength = 0
        self.photo = None
        self.photo_key = None
        self.resize_job = None
        self.bind("<Configure>", self.queue_redraw)
        self.bind("<Destroy>", self.cancel_redraw, add="+")

    @staticmethod
    def _fraction(reading):
        return scaled_fraction(reading.value, reading.ticks[0], reading.ticks[-1])

    def set_reading(self, reading, peak=None, *, animate=False, now=0.0, return_seconds=0):
        """Update the number immediately. Only the visual position can lag."""
        old = self.reading
        if reading == old and peak == self.peak and (animate or self.motion is None) and not return_seconds:
            return
        self.reading, self.peak = reading, peak
        was_visible = self.position is not None
        target = self._fraction(reading)
        structural = (old.title != reading.title or old.ticks != reading.ticks
                      or old.note != reading.note or (old.value is None) != (reading.value is None))
        # Missing RX fields immediately read "—". Only their visual markers
        # travel to the left stop before disappearing. Never synthesise data.
        resting = target if target is not None else 0.0
        if (return_seconds > 0 and old.ticks == reading.ticks
                and self.position is not None and self.position > resting):
            self.motion = (now, self.position, resting, return_seconds)
        elif (not animate or structural or reading.note or target is None
                or self.position is None or self.position == target):
            self.motion = None
            self.position = target
        elif self.motion is None or self.motion[2] != target:
            self.motion = (now, self.position, target, .2)
        if structural or was_visible != (self.position is not None) or not self.photo_key:
            self.redraw()
        else:
            self.itemconfigure("readout", text=reading.readout)
            self._paint()

    def advance(self, now):
        """Time-based easing skips late frames without accumulating a backlog."""
        if self.motion is None:
            return False
        started, origin, target, duration = self.motion
        t = max(0.0, (now - started) / duration)
        if t >= 1:
            self.position, self.motion = target, None
            if self.reading.value is None:
                self.position = None
                self.redraw()
                return False
        else:
            self.position = origin + (target - origin) * t*t*(3-2*t)
        self._paint()
        return self.motion is not None

    def set_appearance(self, settings, wallpaper):
        slot = COLOUR_SLOTS[self.index]
        self.accent = settings.accents[slot]
        self.drag_color = settings.trails[slot]
        self.face = settings.face
        self.layout = settings.layout
        self.wallpaper = wallpaper
        self.image_strength = settings.image_strength
        self.photo_key = None
        self.configure(background=BACKGROUND)
        self.redraw()

    def _surface(self, w, h, ink, muted):
        """Cache the glass/bezel independently of the live needle."""
        has_art = self.wallpaper is not None and self.wallpaper.source is not None and self.image_strength
        geometry = ()
        if has_art:
            parent = self.master
            geometry = (self.wallpaper.generation, self.image_strength,
                        parent.winfo_width(), parent.winfo_height(), self.winfo_x(), self.winfo_y())
        key = (w, h, self.face, self.accent, self.layout, self.reading.ticks, geometry)
        if key != self.photo_key:
            from PIL import ImageTk
            artwork = None
            if has_art:
                artwork = self.wallpaper.tile(*geometry[2:], w, h, self.face, self.image_strength)
            surface = render_surface(w, h, self.face, self.accent, artwork)
            if self.layout == "Analogue" and not self.compact:
                cy = h-40
                radius = max(12, min(w*.40, cy-34))
                # The RF scale fills its wide face even when height is limited.
                self.dial = w/2, cy, w*.45 if self.index == 0 else radius, radius
                draw_scale(surface, self.dial, self.reading.ticks, self.face, self.accent, ink, muted)
            self.photo = ImageTk.PhotoImage(surface, master=self)
            self.photo_key = key
        tags = ("surface", "artwork") if has_art else ("surface",)
        self.create_image(0, 0, anchor="nw", image=self.photo, tags=tags)

    def _bars(self, w, h, ink, muted):
        low, high = self.reading.ticks[0], self.reading.ticks[-1]
        left, width = 24, max(1, w-48)
        n = 60 if self.index == 0 else 20
        step = width/n
        y0, y1 = max(32, h*.34), max(44, h*.56)
        self.bar_geometry = (left, width, y0, y1)
        self.bar_palette = (mix(self.face, ink, .12), self.accent,
                            mix(self.face, self.drag_color, .6))
        self.segments = [self.create_rectangle(left+i*step, y0, left+(i+1)*step-2, y1,
                         fill=self.bar_palette[0], outline="", tags="segment") for i in range(n)]
        self.bar_states = [0]*n
        for value in self.reading.ticks:
            x = left+width*(value-low)/(high-low)
            self.create_line(x, y1+2, x, y1+7, fill=muted)
            self.create_text(x, y1+9, text=f"{value:g}", fill=ink, font=ui_font(8), anchor="n")
        if self.position is not None:
            self.marker = self.create_line(0,0,0,0,fill=ink,width=2,tags="needle")
            self.peak_line = self.create_line(0,0,0,0,fill=self.drag_color,width=2,tags="trail")

    def _fade(self, w, h, ink, muted):
        """Continuous coloured fill, large numeric value, and thin peak marker."""
        left, width = 21, max(1, w-42)
        y0, y1 = max(36, h*.58), max(44, h*.69)
        self.fade_geometry = (left, width, y0, y1)
        self.create_rectangle(left, y0, left+width, y1, fill=mix(self.face, ink, .12),
                              outline="", tags="fade-track")
        count = 80 if self.index == 0 else 1
        self.fade_segments = []
        self.fade_ends = [-1.0]*count
        if self.position is not None:
            for i in range(count):
                color = rag_color(i/max(1, count-1)) if self.index == 0 else self.accent
                self.fade_segments.append(self.create_rectangle(0, 0, 0, 0, fill=color,
                                               outline="", tags="fade-fill", state="hidden"))
            self.peak_line = self.create_line(0,0,0,0,fill=self.drag_color,width=2,tags="trail")
        self.create_text(left, y1+3, text=f"{self.reading.ticks[0]:g}", fill=muted,
                         anchor="nw", font=ui_font(8))
        self.create_text(left+width, y1+3, text=f"{self.reading.ticks[-1]:g}", fill=muted,
                         anchor="ne", font=ui_font(8))

    def _point(self, fraction, scale=1):
        return dial_point(self.dial, fraction, scale)

    def _analogue(self, w, h, ink, muted):
        cx, cy = self.dial[:2]
        if self.position is None:
            self.create_oval(cx-4,cy-4,cx+4,cy+4,fill=mix(self.face,ink,.2),outline=muted)
            return
        color = AMBER if self.reading.note == "Outside scale" else self.accent
        self.peak_shadow = self.create_line(0,0,0,0,fill=mix(self.face,self.drag_color,.45),
                                            width=5, capstyle="round", tags="trail")
        self.peak_line = self.create_line(0,0,0,0,fill=self.drag_color,width=2,tags="trail")
        self.shadow = self.create_line(0,0,0,0,fill=mix(self.face,color,.35),width=5,capstyle="round")
        self.marker = self.create_line(0,0,0,0,fill=color,width=2,capstyle="round",tags="needle")
        self.create_oval(cx-7,cy-7,cx+7,cy+7,fill="#182939",outline=muted,width=1,tags="needle")
        self.create_oval(cx-4,cy-4,cx+4,cy+4,fill=color,outline="",tags="needle")

    def _compact_swr(self, w, h, ink, muted):
        """Compact horizontal SWR instrument: title and value above the scale."""
        top = min(16, max(8, h//4))
        self.create_text(12, top, anchor="w", text=self.reading.title,
                         fill=ink, font=ui_font(9, bold=True))
        self.create_text(w-12, top, anchor="e", text=self.reading.readout,
                         fill=self.accent if self.reading.value is not None else muted,
                         font=ui_font(14, mono=True, bold=True), tags="readout")
        left, width = 14, max(1, w-28)
        y0 = max(top+12, int(h*.47))
        y1 = min(max(y0+5, int(h*.64)), h-12)
        self.compact_geometry = (left, width, y0, y1)
        self.create_rectangle(left, y0, left+width, y1,
                              outline="", fill=mix(self.face, ink, .16), tags="swr-track")
        if self.position is not None:
            self.compact_fill = self.create_rectangle(left, y0, left, y1, outline="",
                                                      fill=self.accent, tags="swr-fill")
            self.marker = self.create_line(0,0,0,0, width=2, fill=ink, tags="needle")
            self.peak_line = self.create_line(0,0,0,0, width=2, fill=self.drag_color, tags="trail")
        if h >= 59:
            self.create_text(left, y1+3, text="1", anchor="nw", fill=muted, font=ui_font(8))
            self.create_text(left+width, y1+3, text="5", anchor="ne", fill=muted, font=ui_font(8))
            if self.reading.note:
                self.create_text(w/2, y1+3, text=self.reading.note, anchor="n",
                                 fill=AMBER if self.reading.note == "Outside scale" else muted,
                                 font=ui_font(8))

    def _paint(self):
        f = self.position
        if f is None:
            return
        low, high = self.reading.ticks[0], self.reading.ticks[-1]
        peak = scaled_fraction(self.peak, low, high)
        trail = self.reading.value is not None and peak is not None and peak > max(f, self._fraction(self.reading))
        if self.trail_visible != trail:
            self.itemconfigure("trail", state="normal" if trail else "hidden")
            self.trail_visible = trail
        if self.compact:
            left, width, y0, y1 = self.compact_geometry
            x = left+width*f
            self.coords(self.compact_fill, left, y0, x, y1)
            self.coords(self.marker, x, y0-2, x, y1+2)
            if trail:
                x = left+width*peak
                self.coords(self.peak_line, x, y0-2, x, y1+2)
        elif self.layout == "Segmented bars":
            left, width, y0, y1 = self.bar_geometry
            count = len(self.segments)
            lit = int(f*count)
            held = int(peak*count) if trail else 0
            for i, item in enumerate(self.segments):
                state = 1 if i < lit else 2 if i < held else 0
                if state != self.bar_states[i]:
                    self.itemconfigure(item, fill=self.bar_palette[state])
                    self.bar_states[i] = state
            x = left+width*f
            self.coords(self.marker, x, y0-3, x, y1+3)
            if trail:
                x = left+width*peak
                self.coords(self.peak_line, x, y0-3, x, y1+3)
        elif self.layout == "RAG fade":
            left, width, y0, y1 = self.fade_geometry
            n = len(self.fade_segments)
            for i, item in enumerate(self.fade_segments):
                start = i/n
                end = max(start, min(f, (i+1)/n))
                if self.fade_ends[i] == end:
                    continue
                self.fade_ends[i] = end
                if end > start:
                    # Adjacent rectangles have no gaps: a smooth gradient.
                    self.coords(item, left+width*start, y0, left+width*end, y1)
                    self.itemconfigure(item, state="normal")
                else:
                    self.itemconfigure(item, state="hidden")
            if trail:
                x = left+width*peak
                self.coords(self.peak_line, x, y0-3, x, y1+3)
            if self.index == 0 and self.reading.value is not None:
                self.itemconfigure("readout", fill=rag_color(self._fraction(self.reading)))
        else:
            cx, cy = self.dial[:2]
            x, y = self._point(f, .96)
            self.coords(self.shadow, cx, cy, x, y)
            self.coords(self.marker, cx, cy, x, y)
            if trail and peak != self.peak_position:
                self.coords(self.peak_shadow, *self._point(peak,.8), *self._point(peak,1.03))
                self.coords(self.peak_line, *self._point(peak,.8), *self._point(peak,1.03))
                self.peak_position = peak

    def queue_redraw(self, event=None):
        """Coalesce expensive Pillow face renders during window resizing."""
        if self.resize_job is None:
            self.resize_job = self.after(40, self._flush_redraw)

    def _flush_redraw(self):
        self.resize_job = None
        self.redraw()

    def cancel_redraw(self, event=None):
        if self.resize_job is not None:
            self.after_cancel(self.resize_job)
            self.resize_job = None

    def redraw(self, event=None):
        """Rebuild the face only on layout, scale or availability changes."""
        self.cancel_redraw()
        self.delete("all")
        w = self.winfo_width() if self.winfo_width() > 10 else 270
        h = self.winfo_height() if self.winfo_height() > 10 else (85 if self.compact else 170)
        reading = self.reading
        ink = high_contrast(self.face)
        muted = mix(ink,self.face,.28)
        self._surface(w, h, ink, muted)
        self.trail_visible = self.peak_position = None
        if self.compact:
            self._compact_swr(w, h, ink, muted)
            self._paint()
            return
        self.create_text(17, 20, anchor="w", text=reading.title, fill=ink,
                         font=ui_font(10, bold=True))
        if reading.note and self.layout != "RAG fade":
            self.create_text(w-17, 20, anchor="e", text=reading.note,
                             fill=AMBER if reading.note == "Outside scale" else muted,
                             font=ui_font(8))
        self.trail_visible = self.peak_position = None
        if self.layout == "Segmented bars":
            self._bars(w,h,ink,muted)
        elif self.layout == "RAG fade":
            self._fade(w,h,ink,muted)
        else:
            self._analogue(w,h,ink,muted)
        if self.layout == "RAG fade":
            size = max(12, min(33, int(w*.085), int(h*.22)))
            self.create_text(w/2, h*.40, text=reading.readout,
                             fill=self.accent if reading.value is not None else muted,
                             font=ui_font(size, mono=True, bold=True), tags="readout")
            if reading.note:
                self.create_text(w/2, h-21, text=reading.note,
                                 fill=AMBER if reading.note == "Outside scale" else MUTED,
                                 font=ui_font(9))
        else:
            self.create_text(w/2,h-21,text=reading.readout,fill=self.accent if reading.value is not None else MUTED,
                             font=ui_font(13, mono=True, bold=True), tags="readout")
        self._paint()

