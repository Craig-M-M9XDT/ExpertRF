import unittest

from analogue_meters import DEMO_STATUS, meter_readings, number, scaled_fraction, rag_color, GREEN, AMBER, RED


def status(**values):
    raw = list(DEMO_STATUS)
    for index, value in values.items():
        raw[int(index[1:])] = value
    return tuple(raw)


class MeterTests(unittest.TestCase):
    def test_rag_fade_color_interpolation(self):
        self.assertEqual(rag_color(-1), GREEN)
        self.assertEqual(rag_color(0), GREEN)
        self.assertEqual(rag_color(.6), AMBER)
        self.assertEqual(rag_color(1), RED)
        self.assertEqual(rag_color(2), RED)
        self.assertNotIn(rag_color(.3), (GREEN, AMBER, RED))
        self.assertNotIn(rag_color(.8), (GREEN, AMBER, RED))
        for model, level, watts, expected in (("2K-FA", "L", 360, AMBER),
                                               ("2K-FA", "H", 1440, AMBER),
                                               ("1.5K-FA", "H", 1600, RED)):
            reading = meter_readings(status(f0=model, f5=level, f4=str(watts)))[0]
            self.assertEqual(rag_color(scaled_fraction(reading.value, reading.ticks[0],
                                                        reading.ticks[-1])), expected)

    def test_disconnected(self):
        gauges = meter_readings(None)
        self.assertEqual(len(gauges), 6)
        self.assertTrue(all(g.value is None and g.readout == "—" and g.note == "Offline" for g in gauges))

    def test_correct_field_mapping(self):
        gauges = meter_readings(DEMO_STATUS)
        self.assertEqual([g.value for g in gauges], [845, 1.28, 48.1, 27.6, 1.55, 42])
        self.assertEqual(gauges[0].readout, "845 W")
        self.assertEqual(gauges[0].ticks[-1], 1000)

    def test_atu_and_antenna_swr_independent(self):
        for antenna, expected in (("0.00", None), ("1.00", 1.), ("3.92", 3.92), ("inf", None), ("", None)):
            readings = meter_readings(status(f0="2K-FA", f10="1.12", f11=antenna))
            self.assertEqual([g.title for g in readings],
                             ["RF OUTPUT", "ATU SWR", "PA VOLTAGE", "PA CURRENT", "ANTENNA SWR", "UPPER SINK"])
            self.assertEqual(readings[1].readout, "1.12")
            self.assertEqual(readings[4].value, expected)
        readings = meter_readings(status(f10="0.00", f11="1.01"))
        self.assertIsNone(readings[1].value)
        self.assertEqual(readings[4].readout, "1.01")
        legacy = meter_readings(status(f0="1K-FA", f10="1.12", f11="12.5"))
        self.assertIsNone(legacy[4].value)
        self.assertIn("Not reported", legacy[4].note)
        rx = meter_readings(status(f2="RX", f10="1.12", f11="3.92"))
        self.assertIsNone(rx[1].value)
        self.assertIsNone(rx[4].value)

    def test_power_range_is_model_specific_and_overflow_is_labelled(self):
        gauge = meter_readings(status(f0="1.5K-FA", f4="1800", f5="H"))[0]
        self.assertEqual(gauge.ticks[-1], 1600)
        self.assertEqual(gauge.readout, "1800 W")
        self.assertEqual(gauge.note, "Outside scale")
        self.assertEqual(scaled_fraction(gauge.value, 0, 1600), 1)

    def test_invalid_values_are_not_fake_zero(self):
        for value in ("NaN", "inf", "bad", "", None):
            self.assertIsNone(number(value))
        gauges = meter_readings(status(f4="invalid", f10="0.00", f11="nan", f12="-1", f13="x"))
        self.assertTrue(all(g.value is None for g in gauges[:-1]))

    def test_2k_real_watt_scales(self):
        for level, ticks in (("L", (0, 150, 300, 450, 600)), ("M", (0, 300, 600, 900, 1200)),
                             ("H", (0, 600, 1200, 1800, 2400))):
            for watts in (*ticks, ticks[-1]-1, ticks[-1]+1):
                gauge = meter_readings(status(f0="2K-FA", f4=str(watts), f5=level))[0]
                self.assertEqual(gauge.ticks, ticks)
                self.assertEqual(gauge.value, watts)
                self.assertEqual(gauge.readout, f"{watts} W")
                self.assertEqual(gauge.note, "Outside scale" if watts > ticks[-1] else "")
            for model in ("1.3K-FA", "1.5K-FA"):
                other = meter_readings(status(f0=model, f5=level))[0]
                maximum = 1500 if model == "1.3K-FA" else 1600
                self.assertEqual(other.ticks[-1], {"L":500, "M":1000, "H":maximum}[level])
                self.assertEqual(other.readout, "845 W")

    def test_rx_without_rf(self):
        gauges = meter_readings(status(f2="RX", f4="0000", f10="0.00", f11="0.00", f12="0.0", f13="0.0"))
        self.assertEqual(gauges[0].value, 0)
        self.assertTrue(all(g.value is None for g in gauges[1:-1]))
        self.assertEqual(gauges[-1].value, 42)

    def test_temperature_scale_does_not_convert_raw_reading(self):
        for setting, unit, end in (("As reported", "°", 120), ("°C", "°C", 120), ("°F", "°F", 248)):
            gauge = meter_readings(status(f14="105"), setting)[-1]
            self.assertEqual(gauge.value, 105)
            self.assertEqual(gauge.readout, f"105 {unit}")
            self.assertEqual(gauge.ticks[-1], end)

    def test_domed_surface_preserves_artwork_and_rounded_corners(self):
        from PIL import Image
        from meter_surface import render_surface, BACKGROUND
        surface = render_surface(300, 180, "#142131", "#00B4D8")
        artwork = Image.new("RGB", (300,180), "#4F7596")
        custom = render_surface(300, 180, "#142131", "#00B4D8", artwork)
        self.assertEqual(surface.size,(300,180))
        self.assertEqual(surface.getpixel((0,0)),(15,15,26))
        self.assertNotEqual(surface.getpixel((150,20)),surface.getpixel((150,110)))
        self.assertNotEqual(surface.getpixel((150,70)),custom.getpixel((150,70)))
        self.assertEqual(custom.getpixel((0,0)),surface.getpixel((0,0)))

    def test_fraction(self):
        for value, expect in ((None, None), (0, 0), (1, 0), (3, .5), (5, 1), (9, 1)):
            self.assertEqual(scaled_fraction(value, 1, 5), expect)
