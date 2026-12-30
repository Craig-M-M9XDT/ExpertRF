"""Display tests from SPE meter graduations. All TX samples are synthetic."""
import unittest

from amp_connection import parse_status
from analogue_meters import DEMO_STATUS, meter_readings, rf_reading, scaled_fraction
from legacy_protocol import parse_legacy_status
from meter_samples import MeterSamples
from meter_scales import power_face
from test_legacy_protocol import packet
from test_status_frame_matrix import fixture, REVISIONS


class ScaleMatrix(unittest.TestCase):
    def test_both_wire_formats_all_power_levels(self):
        for model, maxima in (("13K", (500, 1000, 1500)), ("15K", (500, 1000, 1600)),
                              ("15T", (500, 1000, 1600)), ("20K", (600, 1200, 2400)),
                              ("10T", (500, 1000))):
            labels = ("HALF", "FULL") if model == "10T" else ("LOW", "MID", "MAX")
            for extended in (False, True):
                for level, label, end in zip("LMH", labels, maxima):
                    with self.subTest(model=model, extended=extended, level=level):
                        s = parse_status(fixture(model, extended, (b"S,R", b"O,T"),
                                         (b",L,", f",{level},".encode()),
                                         (b"0000", f"{end//2:04}".encode())))
                        self.assertEqual(power_face(s).level, label)
                        rf, atu, volts, amps, ant, temp = meter_readings(s)
                        self.assertEqual(rf.ticks, (0, end/4, end/2, end*.75, end))
                        self.assertEqual(rf.value, end/2)
                        self.assertEqual(rf.readout, f"{end//2} W")
                        self.assertEqual(volts.ticks, (0, 15, 30, 45, 60))
                        self.assertEqual(amps.ticks[-1], 80 if model == "20K" else 50)
                        for n in (0, end/4, end, end+1):
                            r = rf_reading(s, n)
                            self.assertEqual(r.value, n)
                            self.assertEqual(r.note, "Outside scale" if n>end else "")
                            self.assertEqual(scaled_fraction(r.value, *r.ticks[::4]), min(1, n/end))

    def test_original_1k_all_three_protocol_revisions_and_standby(self):
        for rev in REVISIONS:
            for flags, expected, label in ((6,600,"HALF"),(22,1200,"FULL"),(4,200,"HALF")):
                s = parse_legacy_status(packet(revision=rev, flags=flags, watts=1234))
                rf, swr, v, i, ant, t = meter_readings(s, "°F")
                self.assertEqual(power_face(s).level, label)
                self.assertEqual(rf.ticks[-1], expected)
                self.assertEqual(rf.readout, "123.4 W")
                self.assertEqual("DRIVE" in rf.title, flags == 4)
                self.assertEqual(swr.value, 1.67 if flags == 4 else None)
                self.assertIsNone(ant.value)
                self.assertTrue(t.readout.endswith("°C"))
                self.assertEqual((v.ticks[-1], i.ticks[-1]), (60, 50))

    def test_13k_four_metre_scale_is_selected_by_band_code_only(self):
        for code, full in zip("LMH", (200,400,800)):
            s = parse_status(fixture("13K",True,(b"S,R",b"O,T"),(b",09,",b",11,"),(b",L,",f",{code},".encode())))
            self.assertEqual(power_face(s).watts, full)
        for model, full in (("15K",1600),("20K",2400),("15T",1600)):
            s = parse_status(fixture(model,False,(b"S,R",b"O,T"),(b",09,",b",11,"),(b",L,",b",H,")))
            self.assertEqual(power_face(s).watts, full)

    def test_no_fictitious_taurus_third_setting(self):
        for model, code in (("10T","H"),("10K","M"),("10K","L")):
            s = parse_status(fixture(model,False,(b"S,R",b"O,T"),(b",L,",f",{code},".encode())))
            self.assertEqual(power_face(s).level, code)
            self.assertEqual(power_face(s).watts, 1000)

    def test_swr_and_pa_keep_values_when_outside_the_display(self):
        s = list(DEMO_STATUS)
        s[10:15] = ("3.04", "5.17", "60.1", "50.5", "125")
        gauges = meter_readings(s)
        self.assertEqual([r.readout for r in gauges[1:]], ["3.04","60.1 V","50.5 A","5.17","125 °"])
        self.assertTrue(all(r.note=="Outside scale" for r in gauges[1:]))
        s[10:15] = ("1.50", "3.00", "45.0", "25.0", "60")
        gauges = meter_readings(s)
        self.assertEqual([scaled_fraction(r.value,r.ticks[0],r.ticks[-1]) for r in gauges[1:]],
                         [.25,.75,.5,.5,.5])
        s[0] = "2K-FA"
        s[13] = "61.2"
        self.assertEqual(meter_readings(s)[3].note, "")
        self.assertEqual(meter_readings(s)[3].value, 61.2)

    def test_selected_temperature_units_align_and_do_not_convert(self):
        for model, end in (("2K-FA",100),("1.5K-Taurus",100),("1.0K-Taurus",100),
                           ("1.3K-FA",120),("1.5K-FA",120)):
            s = list(DEMO_STATUS)
            s[0] = model
            c = meter_readings(s,"°C")[-1]
            f = meter_readings(s,"°F")[-1]
            self.assertEqual(c.ticks[-1],end)
            self.assertEqual(tuple(round(n*1.8+32) for n in c.ticks),f.ticks)
            self.assertEqual(c.value,f.value)
            self.assertEqual(meter_readings(s)[-1].readout,"42 °")

    def test_power_history_is_scoped_to_mode_band_level_and_model(self):
        hist = MeterSamples()
        s = list(DEMO_STATUS)
        for stamp,(model,mode,band,level) in enumerate((
            ("1.3K-FA","Operate","04","M"), ("1.3K-FA","Operate","04","L"),
            ("1.3K-FA","Operate","05","L"), ("1.3K-FA","Standby","05","L"),
            ("1.5K-FA","Standby","05","L"), ("1.3K-FA","Operate","11","H"))):
            s[0],s[1],s[3],s[4],s[5] = model,mode,band,str(500-stamp),level
            hist.add(s,meter_readings(s),stamp)
            self.assertEqual(hist.values(stamp),(500-stamp,500-stamp))
            self.assertEqual(hist.peaks(stamp)[0],500-stamp)

    def test_supplemental_sensors_reject_old_corrupt_and_mismatched_frames(self):
        from dataclasses import replace
        from meter_scales import display_status
        from status_diagnostics import StatusHistory
        for extended in (False, True):
            frame = fixture("20K", extended, (b"000,000,N", b"042,037,N"))
            status = parse_status(frame)
            history = StatusHistory("test")
            history.record(frame, status)
            cap = history.latest()
            self.assertEqual(display_status(status,cap,cap.monotonic)[16:18], ("042","037"))
            for bad in (None, replace(cap, frame=frame[:58]+b"5"+frame[59:]),
                        replace(cap, monotonic=cap.monotonic-5),
                        replace(cap, monotonic=cap.monotonic+1),
                        replace(cap, status=None)):
                self.assertEqual(display_status(status,bad,cap.monotonic), status)

    def test_standby_tx_is_exciter_drive_for_each_modern_model_and_level(self):
        for key in ("13K","15K","20K","15T","10T"):
            for extended in (False, True):
                for code in ("LM" if key == "10T" else "LMH"):
                    for band in ("09","11"):
                        s = parse_status(fixture(key,extended,(b"S,R",b"S,T"),(b",L,",f",{code},".encode()),
                                                 (b",09,",f",{band},".encode()), (b"0000",b"0007")))
                        rf = meter_readings(s)[0]
                        self.assertEqual((rf.title,rf.readout), ("RF DRIVE","7 W"))
                        self.assertEqual(rf.ticks, (0,12.5,25,37.5,50) if band=="11" and key!="20K"
                                         else (0,50,100,150,200))
                        self.assertEqual(rf_reading(s,7,"RF OUTPUT • AVG").title,"RF DRIVE • AVG")

    def test_standby_override_changes_only_the_drive_face_on_every_family(self):
        from meter_scales import LEVELS
        for model, levels in LEVELS.items():
            for code, full in levels.items():
                s = list(DEMO_STATUS)
                s[0],s[1],s[4],s[5] = model,"Standby","125",code
                for scale, end in (("100 W",100),("200 W",200),("Auto",200),("unknown",200)):
                    with self.subTest(model=model, code=code, scale=scale):
                        original = tuple(s)
                        reading = meter_readings(s, standby_scale=scale)[0]
                        self.assertEqual(reading.title,"RF DRIVE")
                        self.assertEqual(reading.value,125)
                        self.assertEqual(reading.ticks,tuple(end*i/4 for i in range(5)))
                        self.assertEqual(reading.note,"Outside scale" if end==100 else "")
                        self.assertEqual(tuple(s), original)
                        operate = list(s)
                        operate[1] = "Operate"
                        self.assertEqual(meter_readings(operate, standby_scale=scale)[0].ticks[-1],full)
                if model not in ("1K-FA","2K-FA"):
                    s[3] = "11"
                    self.assertEqual(power_face(s).watts,50)
                    self.assertEqual(power_face(s,"100 W").watts,100)
                    self.assertEqual(power_face(s,"200 W").watts,200)
