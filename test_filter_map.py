"""Read-only filter checks, no proprietary firmware required."""
from types import SimpleNamespace
import unittest

from firmware_core import FrequencyRow, FirmwareImage
from filter_map import reference_id, path_label, compare_ranges, inspect_frequency, report_for


def sample(rows, ext=".pk1"):
    img = FirmwareImage.__new__(FirmwareImage)
    img.profile = SimpleNamespace(extension=ext, row_size=18 if ext == ".pk1" else 28,
                                  active_rows=154 if ext == ".pk1" else 155)
    img.filename = "test" + ext
    img.sub = rows
    img.cat = []
    return img


def row(low, high, fid, slot=1):
    return FrequencyRow(0, 2, low, high, slot=slot, filter=fid)


class FilterMapTests(unittest.TestCase):
    def test_edges_and_gaps(self):
        for k, before, after in [(1600,None,6),(2700,6,5),(4800,5,4),(8000,4,3),
                                 (12000,3,2),(19000,2,1),(30001,1,None),
                                 (50000,None,0),(54001,0,None)]:
            with self.subTest(k=k):
                self.assertEqual((reference_id(k-1), reference_id(k)), (before, after))
        self.assertEqual(path_label(1), "K3 / K4")
        self.assertEqual(path_label(6), "K13 / K14")
        self.assertEqual(path_label(0), "K1 / K2")

    def test_crossover_split_with_shared_slot_and_gap(self):
        img = sample([row(4518,4600,4), row(4600,5500,4,2), row(49750,54249,0,3)])
        self.assertEqual(compare_ranges(img), [
            (4518,4799,4,5), (49750,49999,0,None), (54001,54249,0,None)])
        self.assertEqual(inspect_frequency(img,4600)["slots"], [1,2])
        self.assertEqual(report_for(img)["mismatch_khz_count"], 282)

    def test_gaps_do_not_imply_a_selection(self):
        reading = inspect_frequency(sample([]),27555)
        self.assertEqual(reading["reference_id"], 1)
        self.assertEqual(reading["stored_ids"], [])
        self.assertEqual(reading["basis"], "schematic only")
        self.assertEqual(inspect_frequency(sample([]),40000)["basis"], "unmapped")

    def test_unmapped_profiles_never_borrow_2k_relays(self):
        for ext in (".pk2",".pk3",".pk4",".pk5",".pk1"):
            img = sample([row(27000,27900,1)],ext)
            img.profile.row_size = 28
            self.assertIsNone(report_for(img)["schematic"])
            reading = inspect_frequency(img,27000)
            self.assertIsNone(reading["reference_id"])
            self.assertIsNone(reading["model_id"])
            self.assertEqual(reading["stored_ids"], [1])
            self.assertIsNone(reading["harmonics"][0]["extra_db"])

    def test_actual_path_takes_priority_on_mismatch(self):
        img = sample([row(5000,5499,5)])
        reading = inspect_frequency(img,5350)
        self.assertEqual(reading["model_id"],5)
        self.assertEqual(reading["reference_id"],4)
        self.assertTrue(reading["mismatch"])
        self.assertEqual(report_for(img)["mismatch_khz_count"],500)

    def test_harmonic_model_and_units(self):
        for freq, h2, h3 in [(2700,.51,37.54),(4800,4.48,59.45),(5350,12.75,45.60),
                             (27000,33.73,49.43),(27555,33.45,51.81),(28500,33.40,57.50)]:
            reading = inspect_frequency(None,freq)
            harmonics = reading["harmonics"]
            self.assertEqual([h["khz"] for h in harmonics],[freq*k for k in range(2,6)])
            for h, expected in zip(harmonics, (h2,h3)):
                self.assertAlmostEqual(h["extra_db"],expected,delta=.015)

    def test_unknown_and_conflicting_rows(self):
        for rows in [[row(26000,28000,25)], [row(26000,27000,1),row(27000,28000,2)]]:
            result = inspect_frequency(sample(rows),27000)
            self.assertIsNone(result["model_id"])
            self.assertTrue(result["mismatch"])


class FilterWindowTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Graphical display required")
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda kind, exc, tb: self.errors.append(exc)

    def tearDown(self):
        self.assertFalse(self.errors)

    def test_selector_view_and_reference_index(self):
        from filter_view import FilterView
        view = FilterView(self.root, selector_sample(), "70000")
        self.root.update()
        self.assertIn("Candidate 0x0001", view.status.cget("text"))
        self.assertEqual(len(view.selectors.selection()), 1)
        view.khz.set("40000")
        self.assertFalse(view.selectors.selection())
        view.destroy()
        view = FilterView(self.root, None, "27000")
        view.book.select(view.index_tab)
        self.root.update()
        self.assertIn("Version index", view.status.cget("text"))
        self.assertNotIn("dB", view.cards[0].cget("text"))
        view.destroy()

    def test_open_from_editor(self):
        from tkinter import ttk
        from legacy_editor import add_legacy_tab
        from filter_view import FilterView
        book = ttk.Notebook(self.root)
        tab = add_legacy_tab(book, local_only=True)
        book.pack()
        self.root.update()
        button = next(c for frame in tab.winfo_children() for c in frame.winfo_children()
                      if isinstance(c, ttk.Button) and c.cget("text") == "Filter map")
        button.invoke()
        self.root.update()
        view = next(c for c in tab.winfo_children() if isinstance(c, FilterView))
        self.assertEqual(view.reading["basis"], "schematic only")
        self.assertEqual(len(view.paths.get_children()), 7)
        view.book.select(view.plot)
        self.root.update()
        self.assertGreater(len(view.plot.find_all()),10)
        view.khz.set("27000")
        self.assertIn("33.7 dB", view.cards[0].cget("text"))
        view.khz.set("bad")
        self.assertIsNone(view.reading)
        view.destroy()

    def test_mismatch_and_unsupported_windows(self):
        from filter_view import FilterView
        img = sample([row(5000,5499,5)])
        view = FilterView(self.root, img, "5350")
        self.root.update()
        self.assertIn("Check crossover", view.status.cget("text"))
        self.assertEqual(len(view.differences.get_children()), 1)
        view.destroy()
        view = FilterView(self.root, sample(img.sub,".pk2"), "5350")
        self.assertIsNone(view.paths)
        self.assertIn("No model", view.cards[0].cget("text"))
        self.assertEqual(len(view.book.tabs()),1)


def selector_sample(ext=".pk2", offset=4090, extra=False):
    from firmware_core import BLOCK_SIZE, block_offset
    from struct import pack
    img = sample([row(26300, 29799, 8), row(49750, 54249, 9),
                  row(65000, 74999, 9), row(4996, 5499, 10)], ext)
    for r, b in zip(img.sub, [8, 9, 11, 10]):
        r.band = b
    p = img.profile
    p.blocks, p.first_bank_blocks, p.fingerprint = 3, 1, "unknown"
    p.active_rows = 172 if ext == ".pk5" else 155
    payload = bytearray(2*BLOCK_SIZE)
    values = pack("<11H", 512, 256, 128, 64, 32, 16, 8, 4, 2, 1, 0x8080)
    payload[offset:offset+22] = values
    if extra:
        payload[100:122] = values
    data = bytearray(block_offset(3))
    for i in range(2):
        data[block_offset(i+1):block_offset(i+1)+BLOCK_SIZE] = payload[i*BLOCK_SIZE:(i+1)*BLOCK_SIZE]
    img.source = bytes(data)
    return img


class SelectorTests(unittest.TestCase):
    def test_no_inference_from_extension_or_ambiguous_data(self):
        from filter_controls import selector_table
        for img in (selector_sample(offset=101), selector_sample(extra=True), sample([], ".pk3")):
            self.assertIsNone(selector_table(img))
        img = selector_sample()
        img.profile.active_rows = 172
        self.assertIsNone(selector_table(img))

    def test_framed_lookup_with_no_rf_claims(self):
        for ext in (".pk2", ".pk3", ".pk4", ".pk5"):
            img = selector_sample(ext)
            for k, fid, value in [(5000,10,"0x8080"), (27000,8,"0x0002"),
                                  (52000,9,"0x0001"), (70000,9,"0x0001")]:
                r = inspect_frequency(img, k)
                self.assertEqual(r["selector_words"], {fid:value})
                self.assertEqual(r["selector"]["payload_offset_hex"], "0xFFA")
                self.assertIsNone(r["selector"]["runtime_field_offset"])
                self.assertIsNone(r["board"])
                self.assertIsNone(r["harmonics"][0]["extra_db"])
            self.assertEqual(inspect_frequency(img, 30000)["selector_words"], {})
            self.assertFalse(any(g["board_paths"] for g in report_for(img)["bands"]))

    def test_board_wiring(self):
        from filter_controls import board_reference
        for i in range(7):
            circuit = board_reference(i)
            self.assertEqual(circuit["connector"], f"J1 pin {i+1}")
            self.assertEqual(circuit["driver"], f"ISO{i+1}")
        self.assertEqual(inspect_frequency(None, 27000)["board"]["coils"], ["L34", "L5", "L6"])
        self.assertIsNone(board_reference(7))
