"""SPE display ranges shared by the desktop and the headless gateway.

Numbers describe graduations on meter faces. No drive, alarm or control
decision should use them. See README for the evidence and protocol limits.
"""
from dataclasses import dataclass

from amp_connection import parse_status


@dataclass(frozen=True)
class PowerFace:
    level: str
    watts: int
    drive: bool = False

    @property
    def ticks(self):
        step = self.watts // 4 if self.watts % 4 == 0 else self.watts / 4
        return tuple(step * i for i in range(5))


# Do not infer a hardware series from a model ID, filename or measured watts.
# The 1.3K series share display endpoints even where their output ratings differ.
LEVELS = {
    "1.3K-FA": {"L": 500, "M": 1000, "H": 1500},
    "1.5K-FA": {"L": 500, "M": 1000, "H": 1600},
    "2K-FA": {"L": 600, "M": 1200, "H": 2400},
    "1.5K-Taurus": {"L": 500, "M": 1000, "H": 1600},
    # The PK5 level slots are HALF, FULL (indices 0 and 1, wire L and M).
    "1.0K-Taurus": {"L": 500, "M": 1000},
    "1K-FA": {"L": 600, "H": 1200},
}
STANDBY_SCALES = ("Auto", "100 W", "200 W")
FOUR_METRES = {"L": 200, "M": 400, "H": 800}
PA_VOLTS = (0, 15, 30, 45, 60)
PA_AMPS = (0, 12.5, 25, 37.5, 50)
PA_AMPS_2K = (0, 20, 40, 60, 80)
ATU_SWR = (1, 1.5, 2, 2.5, 3)
ANTENNA_SWR = (1, 1.5, 2, 3, 4, 5)


def level_labels(model):
    if model == "1K-FA":
        return {"L": "HALF", "H": "FULL"}
    if model == "1.0K-Taurus":
        return {"L": "HALF", "M": "FULL"}
    return {"L": "LOW", "M": "MID", "H": "MAX"}


def power_face(status, standby_scale="Auto"):
    if not status:
        return PowerFace("—", 1500)
    model, level = status[0], status[5]
    levels = LEVELS.get(model)
    if model == "1.3K-FA" and status[3] == "11":
        levels = FOUR_METRES
    if levels and status[1] == "Standby":
        # The RTX meter shows exciter drive while the PA is bypassed.
        # The smaller modern units have a separate 4 m input range.
        four = status[3] == "11" and model not in ("2K-FA", "1K-FA")
        name = level_labels(model).get(level, level)
        end = 50 if four else 200
        if standby_scale in ("100 W", "200 W"):
            end = int(standby_scale.split()[0])
        return PowerFace(name, end, drive=True)
    if not levels or level not in levels:
        # The ambiguous 10K ID and unexpected level codes must not be
        # promoted to a verified setting. Keep the raw code on screen.
        return PowerFace(level, max(levels.values()) if levels else
                         (1000 if model == "1.0K-Taurus?" else 2400))
    name = level_labels(model)[level]
    return PowerFace(name, levels[level])


def temperature_face(model, setting):
    # Legacy protocol has already normalised to Celsius. Modern status has
    # no units flag. The operator selects the panel units, never a conversion.
    if model == "1K-FA":
        return (0, 25, 50, 75, 100), "°C"
    # Include the hotter second-series range where no series ID is sent.
    extended = model in ("1.3K-FA", "1.5K-FA")
    if setting == "°F":
        return ((32, 86, 140, 194, 248) if extended else (32, 77, 122, 167, 212)), "°F"
    if setting == "°C":
        return ((0, 30, 60, 90, 120) if extended else (0, 25, 50, 75, 100)), "°C"
    return (0, 30, 60, 90, 120), "°"


def display_status(status, capture, stamp):
    """Supplement a 2K-FA reading only from its own validated frame."""
    if (len(status) != 16 or status[0] != "2K-FA" or not capture
            or capture.status != status or not 0 <= stamp - capture.monotonic <= 1.5):
        return status
    try:
        extended = parse_status(capture.frame, extended=True)
    except ValueError:
        return status
    return extended if extended[:16] == status else status


def remote_ranges(model, setting):
    """Expose the same endpoints to browser clients, preserving wire fields."""
    temps, unit = temperature_face(model, setting)
    def ends(ticks):
        return ticks[0], ticks[-1]
    ranges = dict(voltage=ends(PA_VOLTS),
                  current=ends(PA_AMPS_2K if model == "2K-FA" else PA_AMPS),
                  atu_swr=ends(ATU_SWR), antenna_swr=ends(ANTENNA_SWR),
                  heatsink=ends(temps))
    if model == "2K-FA":
        ranges.update(lower_heatsink=ends(temps), internal_combiner=ends(temps))
    return ranges, unit
