import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
import unittest
import time
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from live_amp import Monitor
from legacy_editor import add_legacy_tab
from amp_connection import Endpoint, parse_status
from test_live_amp import EXAMPLE, frame


class GuiTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("No graphical display")
        self.root.withdraw()
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True)
        self.monitor = Monitor(self.notebook)
        self.root.update_idletasks()

    def tearDown(self):
        if hasattr(self, "root"):
            self.root.destroy()

    def test_transport_panel_and_control_state(self):
        m = self.monitor
        m.transport.set("SPE LAN-UNIT")
        m.transport_changed()
        self.assertEqual(m.address.winfo_manager(), "grid")
        self.assertEqual(m.port.winfo_manager(), "")
        m.endpoint = Endpoint("LAN", "192.168.1.10")
        m.feeds["amp"] = {"stop": __import__("threading").Event()}
        m.display(parse_status(frame(EXAMPLE)), "")
        self.assertFalse(m.controls["operate"].instate(["disabled"]))
        m.display(parse_status(frame(EXAMPLE.replace(b"S,R", b"O,T"))), "")
        self.assertTrue(m.controls["operate"].instate(["disabled"]))
        m.feeds.clear()
        m.display(None, "Offline")
        self.assertTrue(m.controls["display"].instate(["disabled"]))

    def test_legacy_diagnostic_mode_and_export(self):
        from legacy_protocol import LegacyTrace, LEGACY_MODES, parse_legacy_status
        from test_legacy_protocol import packet
        m = self.monitor
        m.transport.set("Original 1K-FA RS-232")
        m.transport_changed()
        self.assertEqual(m.legacy_mode.winfo_manager(), "grid")
        self.assertEqual(m.legacy_mode.get(), LEGACY_MODES[0])
        trace = LegacyTrace("COM1", LEGACY_MODES[2])
        trace.streaming = True
        m.legacy_trace = trace
        m.endpoint = Endpoint("LEGACY", "COM1", LEGACY_MODES[2], trace)
        m.feeds["amp"] = {"stop": __import__("threading").Event()}
        m.display(parse_legacy_status(packet(flags=0x10, context=0)), "")
        self.assertTrue(all(b.instate(["disabled"]) for b in m.controls.values()))
        self.assertIn("monitor only", m.status.cget("text"))
        m.feeds.clear()
        m.endpoint = None
        with TemporaryDirectory() as directory:
            path = Path(directory) / "report.txt"
            with patch("live_amp.filedialog.asksaveasfilename", return_value=str(path)), patch("live_amp.messagebox.showinfo"):
                m.export_legacy_report()
            self.assertIn("COM1", path.read_text(encoding="utf-8"))

    def test_settings_is_hidden_and_preserves_diagnostics(self):
        m = self.monitor
        self.assertEqual(m.settings.state(), "withdrawn")
        self.assertIs(m.transport.winfo_toplevel(), m.settings)
        self.assertIs(m.port.winfo_toplevel(), m.settings)
        self.assertIs(m.address.winfo_toplevel(), m.settings)
        self.assertIs(m.browser.winfo_toplevel(), m.settings)
        self.assertIs(m.connect.winfo_toplevel(), self.root)
        self.assertIs(m.meter_layout.winfo_toplevel(), m.settings)
        self.assertIs(m.rf_mode.winfo_toplevel(), m.settings)
        self.assertIs(m.status_capture_text.winfo_toplevel(), m.settings)
        self.assertIs(m.meters[0].winfo_toplevel(), self.root)
        self.root.deiconify()
        m.open_settings()
        self.root.update()
        self.assertNotEqual(m.settings.state(), "withdrawn")
        m.settings_tabs.select(m.diagnostics_tab)
        text = m.status_capture_text.get("1.0", "end")
        m.close_settings()
        self.assertEqual(m.settings.state(), "withdrawn")
        self.assertEqual(m.status_capture_text.get("1.0", "end"), text)
        m.open_settings()
        self.assertEqual(m.settings_tabs.select(), str(m.diagnostics_tab))
        m.close_settings()

    def test_connect_without_endpoint_opens_connection_settings(self):
        m = self.monitor
        m.port.set("")
        with patch.object(m, "start_feed") as start:
            m.toggle_port()
            start.assert_not_called()
        self.assertEqual(m.settings_tabs.select(), str(m.connection_tab))
        self.assertIn("Select", m.connection_error.cget("text"))
        self.assertIsNone(m.endpoint)
        m.close_settings()

    def test_rounded_styles_and_vendor_shortcuts(self):
        from rounded_controls import install_rounded_styles
        style = ttk.Style(self.root)
        style.theme_use("clam")
        install_rounded_styles(self.root, style)
        for name in ("TButton", "Nav.TButton", "Selected.Nav.TButton", "Operate.TButton"):
            self.assertTrue(style.layout(name)[0][0].endswith(".rounded"))
        m = self.monitor
        self.assertTrue(all(b.instate(["disabled"]) for b in m.vendor_buttons))
        # Verify every key is visible at a conservative desktop width,
        # not just created. An unsupported glyph once collapsed columns.
        self.root.geometry("960x710")
        self.root.deiconify()
        self.notebook.select(m.panel)
        deadline = time.monotonic()+2
        while time.monotonic() < deadline:
            self.root.update()
            if m.command_panel.winfo_width() > 700:
                break
            time.sleep(.04)
        live_keys = [button for button in m.controls.values()
                     if button.master is m.command_panel] + m.vendor_buttons
        for button in live_keys:
            self.assertTrue(button.winfo_ismapped(), button.cget("text"))
            self.assertGreater(button.winfo_width(), 45, button.cget("text"))
            self.assertLess(button.winfo_reqwidth(), 200, button.cget("text"))
        m.transport.set("SPE LAN-UNIT")
        m.transport_changed()
        self.assertTrue(all(not b.instate(["disabled"]) for b in m.vendor_buttons))
        m.feeds["amp"] = {"stop": __import__("threading").Event()}
        m.refresh_vendor_buttons()
        self.assertTrue(all(b.instate(["disabled"]) for b in m.vendor_buttons))
        m.feeds.clear()

    def test_diagnostics_replaces_segment_tab_and_dashboard_button(self):
        m = self.monitor
        self.assertEqual([m.settings_tabs.tab(tab, "text") for tab in m.settings_tabs.tabs()],
                         ["Connection", "Front panel", "Status diagnostics"])
        self.assertFalse(hasattr(m, "segments"))
        self.assertFalse(hasattr(m, "status_diagnostics_button"))
        m.open_status_diagnostics()
        self.assertEqual(m.settings_tabs.select(), str(m.diagnostics_tab))
        self.assertIs(m.copy_status_button.winfo_toplevel(), m.settings)
        self.assertTrue(m.copy_status_button.instate(["disabled"]))
        self.assertTrue(m.export_status_button.instate(["disabled"]))

    def test_meter_preview_never_arms_controls(self):
        m = self.monitor
        self.assertEqual(len(m.meters), 6)
        self.assertTrue(all(g.reading.value is None for g in m.meters))
        m.meter_demo.set(True)
        m.refresh_meters()
        self.assertIn("DEMO", m.meter_status.cget("text"))
        self.assertIsNone(m.latest)
        self.assertTrue(all(b.instate(["disabled"]) for b in m.controls.values()))
        self.assertTrue(all(g.reading.value is not None for g in m.meters))
        # Connecting must clear the preview, even before real telemetry arrives.
        m.endpoint = Endpoint("USB", "COM5")
        m.display(None, "Connecting")
        self.assertFalse(m.meter_demo.get())
        self.assertTrue(m.demo_button.instate(["disabled"]))
        self.assertTrue(all(g.reading.value is None for g in m.meters))

    def test_meter_draw_and_live_disconnect(self):
        m = self.monitor
        self.root.geometry("1040x750")
        self.root.deiconify()
        self.notebook.select(m.panel)
        deadline = time.monotonic()+2
        # A mapped Tk window needs the platform's Map/Configure events,
        # not only idle geometry calculations.
        while time.monotonic() < deadline:
            self.root.update()
            if m.meters[0].winfo_width() > 150:
                break
            time.sleep(.04)
        geometry = [(str(w), w.winfo_ismapped(), w.winfo_width(), w.winfo_height(),
                     w.winfo_reqwidth(), w.winfo_reqheight()) for w in
                    (self.root, self.notebook, m.panel, m.front_panel, m.meters[0])]

        m.endpoint = Endpoint("USB", "COM5")
        m.display(parse_status(frame(EXAMPLE.replace(b"S,R", b"O,T").replace(b"0000", b"0750"))), "")
        self.assertEqual(m.meters[0].reading.readout, "750 W")
        self.assertEqual(m.meters[0].reading.note, "Outside scale")
        self.assertTrue(m.meters[0].find_withtag("needle"))
        self.assertTrue(m.meters[0].find_withtag("surface"))
        self.assertGreater(m.meters[0].winfo_width(), 150, geometry)
        self.assertGreater(m.meters[0].winfo_height(), 90, geometry)
        # A missing SWR must not look like a zero or display a needle.
        self.assertFalse(m.meters[1].find_withtag("needle"))
        m.endpoint = None
        m.display(None, "Offline")
        self.assertFalse(m.meters[0].find_withtag("needle"))
        self.assertEqual(m.meters[0].reading.readout, "—")

    def test_saved_colours_follow_their_original_instruments(self):
        m = self.monitor
        m.appearance.accents = [f"#{i:06X}" for i in range(1, 7)]
        m.appearance.trails = [f"#{i:06X}" for i in range(11, 17)]
        with patch("live_amp.save_appearance"):
            m.apply_appearance()
        order = (0, 2, 3, 4, 1, 5)
        self.assertEqual([g.accent for g in m.meters], [m.appearance.accents[i] for i in order])
        self.assertEqual([g.drag_color for g in m.meters], [m.appearance.trails[i] for i in order])
        with patch("live_amp.save_appearance"), patch("meter_appearance.colorchooser.askcolor",
                                                      return_value=(None, "#123456")):
            m.open_appearance()
            chooser = m.appearance_dialog
            self.assertEqual(tuple(chooser.selection.cget("values")), ("All meters", "RF output",
                             "ATU SWR", "PA voltage", "PA current", "Antenna SWR", "Temperature"))
            chooser.selection.set("ATU SWR")
            chooser.choose_color("accents")
            self.assertEqual(m.meters[1].accent, "#123456")
            self.assertEqual(m.appearance.accents[1], "#000002")
            self.assertEqual(m.appearance.accents[2], "#123456")
            chooser.destroy()

    def test_custom_bars_artwork_and_drag(self):
        from PIL import Image
        m = self.monitor
        with TemporaryDirectory() as directory:
            path=Path(directory)/"art.png"
            Image.new("RGB",(200,100),"#336688").save(path)
            m.wallpaper.load(path)
            m.appearance.layout="Segmented bars"
            m.appearance.accents[0]="#4DD87A"
            m.appearance.trails[0]="#E678D0"
            m.meter_demo.set(True)
            m.rf_mode.set("AVG (samples)")
            with patch("live_amp.save_appearance"):
                m.apply_appearance()
            self.assertEqual(m.meters[0].reading.readout,"0.675 kW")
            self.assertTrue(m.meters[0].find_withtag("artwork"))
            self.assertEqual(len(m.meters[0].find_withtag("segment")),60)
            self.assertTrue(m.meters[0].find_withtag("trail"))
            self.assertTrue(m.meters[0].find_withtag("needle"))
            self.assertIsNone(m.latest)
            m.rf_mode.set("PEP proxy (sample peak)")
            m.refresh_meters()
            self.assertEqual(m.meters[0].reading.readout,"1.080 kW")

    def test_rag_fade_layout_uses_gradient_and_offline_blank(self):
        from analogue_meters import rag_color, make_reading
        m = self.monitor
        m.appearance.layout = "RAG fade"
        with patch("live_amp.save_appearance"):
            m.apply_appearance()
        meter = m.meters[0]
        meter.set_reading(make_reading("RF OUTPUT", (0, 600, 1200, 1800, 2400), 1440, "W"))
        self.assertEqual(m.meter_layout.get(), "RAG fade")
        fills = meter.find_withtag("fade-fill")
        self.assertEqual(len(fills), 80)
        self.assertEqual(meter.itemcget(fills[0], "fill"), rag_color(0))
        self.assertEqual(meter.itemcget(fills[-1], "fill"), rag_color(1))
        self.assertEqual(meter.itemcget("readout", "fill"), rag_color(.6))
        self.assertEqual(meter.itemcget(fills[-1], "state"), "hidden")
        meter.set_reading(make_reading("RF OUTPUT", (0, 600, 1200, 1800, 2400), 2400, "W"))
        self.assertEqual(meter.itemcget(fills[-1], "state"), "normal")
        meter.set_reading(make_reading("RF OUTPUT", (0, 600, 1200, 1800, 2400), None, "W"))
        self.assertFalse(meter.find_withtag("fade-fill"))
        self.assertEqual(meter.itemcget("readout", "text"), "—")

    def test_legacy_visible_row_order(self):
        tab = add_legacy_tab(self.notebook, local_only=True)
        fields = next(child for child in tab.winfo_children() if isinstance(child, ttk.LabelFrame))
        names = {int(child.grid_info()["row"]): child.cget("text")
                 for child in fields.winfo_children()
                 if isinstance(child, ttk.Label) and int(child.grid_info()["column"]) == 0}
        self.assertEqual([names[i] for i in (1,2,3,4)], ["160 m", "80 m", "60 m", "40 m"])
        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)
        texts = [child.cget("text") for child in descendants(tab)
                 if isinstance(child, (ttk.Button, ttk.Checkbutton))]
        self.assertIn("Apply continuous HF preset", texts)
        self.assertNotIn("11 m split preset", texts)

    def test_live_remote_server_button(self):
        import socket
        from urllib.request import urlopen
        m=self.monitor
        self.root.geometry("960x700")
        self.notebook.select(m.panel)
        self.root.deiconify()
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            self.root.update()
            if m.remote_button.winfo_viewable():
                break
            time.sleep(.02)
        self.assertTrue(m.remote_button.winfo_viewable())
        self.assertGreater(m.remote_button.winfo_width(),50)
        self.assertEqual(m.remote_button.cget("text"),"Remote…")
        self.assertEqual(m.remote_button.winfo_manager(),"pack")
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        from remote_single import SingleRemote
        m.remote=SingleRemote(m)
        m.remote.panel.settings_path=Path(temp.name)/"remote.json"
        m.remote.panel.login_path=Path(temp.name)/"login.json"
        m.remote_button.invoke()
        self.assertTrue(m.remote.panel.single)
        with socket.socket() as holder:
            holder.bind(("127.0.0.1",0))
            port=holder.getsockname()[1]
        m.remote.panel.port.set(str(port))
        m.remote.panel.start()
        try:
            self.assertIsNotNone(m.remote.panel.gateway)
            self.assertFalse(m.remote.panel.gateway.hub.control)
            self.assertEqual(m.remote_button.cget("text"),"Remote • monitor")
            with urlopen(m.remote.panel.gateway.url,timeout=2) as response:
                self.assertIn(b"AmpSuite Remote",response.read())
        finally:
            m.remote.stop()
        self.assertEqual(m.remote_button.cget("text"),"Remote…")
