"""End-to-end, offline UI checks with a synthetic 2K-FA on a private transport."""
import time
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from amp_connection import REQUEST, LCD_REQUEST
from analogue_meters import DEMO_STATUS
from live_amp import Monitor
from test_amp_menu import screen_frame
from test_live_amp import frame, EXAMPLE


class SimulatedAmp:
    def __init__(self):
        self.data = EXAMPLE
        self.keys = []
        self.reply = b""
        self.screen = screen_frame("Standby")
        self.closed = False
        self.bad_ack = False
        self.no_light_ack = False
        self.accept_standby = True
        self.light_on_tune = False
        self.reads = 0

    def reset_input_buffer(self):
        self.reply = b""

    def write(self, packet):
        if packet == REQUEST:
            self.reply = frame(self.data)[:-2] + b",\r\n"
        elif packet == LCD_REQUEST:
            self.reads += 1
            self.reply = self.screen
        else:
            self.keys.append(packet)
            code = packet[4]
            self.reply = bytes((170, 170, 170, 1, code, code if not self.bad_ack else 0))
            if self.no_light_ack and code in (0x82, 0x83):
                self.reply = b""
            elif code == 9 and self.light_on_tune:
                self.screen = screen_frame("Standby", flags=0xb801)
            elif code == 13 and self.accept_standby:
                self.data = (self.data.replace(b"O,R", b"S,R") if b"O,R" in self.data
                             else self.data.replace(b"S,R", b"O,R"))
            elif code == 17:
                self.screen = screen_frame("SETUP")
            elif code in (15, 16):
                self.screen = screen_frame("ANTENNA" if code == 15 else "CAT")
        return len(packet)

    def read(self, count):
        # Keep the real frame parser, including fragmented reads and ACKs.
        size = min(count, 21)
        part, self.reply = self.reply[:size], self.reply[size:]
        if not part:
            time.sleep(.01)
        return part

    def close(self):
        self.closed = True


class PanelWorkflow(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Desktop unavailable")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.amp = SimulatedAmp()
        hook = patch("live_amp.open_endpoint", return_value=self.amp)
        hook.start()
        self.addCleanup(hook.stop)
        self.errors = []
        self.root.report_callback_exception = lambda tp, value, tb: self.errors.append(value)
        self.board = ttk.Notebook(self.root)
        self.board.pack(fill="both", expand=True)
        self.m = Monitor(self.board)
        self.m.port.set("SIMULATED")
        self.root.geometry("1040x750")
        self.root.deiconify()
        self.root.update()
        self.addCleanup(self.stop)

    def stop(self):
        if "amp" in self.m.feeds:
            self.m.disconnected("Offline")
        for worker in self.m.retired:
            worker.join(1)
        self.assertFalse(self.errors)

    def wait_for(self, predicate, timeout=3):
        until = time.perf_counter()+timeout
        while time.perf_counter() < until:
            self.root.update()
            if self.errors:
                raise self.errors[0]
            if predicate():
                return
            time.sleep(.008)
        self.fail(f"No expected state before timeout, status {self.m.status.cget('text')}")

    def connect_and_open(self):
        self.assertTrue(self.m.menu_button.instate(["disabled"]))
        self.m.connect.invoke()
        self.wait_for(lambda: self.m.latest)
        self.m.menu_button.invoke()
        self.assertIsNotNone(self.m.menu)
        return self.m.menu

    def test_com9_15k_capture_reaches_dashboard_and_diagnostics(self):
        from test_status_frame_matrix import CAPTURE
        self.amp.data = CAPTURE[4:71]
        self.m.port.set("COM9")
        self.m.connect.invoke()
        self.wait_for(lambda: self.m.latest and self.m.status_history.count >= 2)
        self.assertEqual(self.m.endpoint.label, "USB / serial COM9")
        self.assertEqual([self.m.values[i].cget("text") for i in (0, 1, 2, 15)],
                         ["1.5K-FA", "Standby", "RX", "N / N"])
        self.assertEqual(self.m.status_history.latest().frame, CAPTURE)
        self.assertIn("Parser: ACCEPTED", self.m.status_history.report())
        self.assertNotIn("Parser: REJECTED", self.m.status_history.report())
        self.assertEqual(self.amp.keys, [])
        self.m.connect.invoke()
        self.wait_for(lambda: self.amp.closed)
        self.assertIsNone(self.m.latest)
        self.assertTrue(self.m.controls["operate"].instate(["disabled"]))

    def test_power_off_and_explicit_wake_reconnect(self):
        from test_usb_wake import Port
        m = self.m
        self.assertTrue(m.power_on.instate(["disabled"]))
        m.connect.invoke()
        self.wait_for(lambda: m.latest is not None)
        self.assertTrue(m.power_on.instate(["disabled"]))
        with patch("live_amp.messagebox.askyesno", return_value=True):
            m.controls["power_off"].invoke()
        self.wait_for(lambda: not m.retired and "amp" not in m.feeds)
        self.assertFalse(m.power_on.instate(["disabled"]))
        self.assertIn(bytes.fromhex("55 55 55 01 0A 0A"), self.amp.keys)
        self.assertTrue(m.controls["operate"].instate(["disabled"]))
        wake, verify = Port(), SimulatedAmp()
        with patch("amp_connection.open_endpoint", side_effect=[wake, verify]) as opens:
            with patch("live_amp.messagebox.askyesno", return_value=True):
                m.power_on.invoke()
            self.assertTrue(m.controls["operate"].instate(["disabled"]))
            self.wait_for(lambda: m.latest is not None and m.latest[0] == "2K-FA", timeout=5)
            self.assertEqual(opens.call_count, 2)
        self.assertEqual(wake.events,[("dtr",True),("dtr",False),("rts",True),("dtr",True),("rts",False),("close",)])
        self.assertTrue(m.power_on.instate(["disabled"]))
        self.assertEqual(verify.keys, [])
        self.assertIn("verified", m.control_note.cget("text"))

    def test_15k_power_on_uses_same_model_verification(self):
        from test_usb_wake import Port
        m = self.m
        self.amp.data = EXAMPLE.replace(b"20K",b"15K")
        m.connect.invoke()
        self.wait_for(lambda: m.latest is not None and m.latest[0] == "1.5K-FA")
        with patch("live_amp.messagebox.askyesno", return_value=True):
            m.controls["power_off"].invoke()
        self.wait_for(lambda: not m.retired and "amp" not in m.feeds)
        self.assertFalse(m.power_on.instate(["disabled"]))
        wake, verify = Port(), SimulatedAmp()
        verify.data = self.amp.data
        with patch("amp_connection.open_endpoint", side_effect=[wake,verify]) as opens:
            with patch("live_amp.messagebox.askyesno", return_value=True) as confirm:
                m.power_on.invoke()
            self.assertIn("1.5K-FA",confirm.call_args.args[1])
            self.wait_for(lambda: m.latest is not None and m.latest[0] == "1.5K-FA",timeout=5)
            self.assertEqual(opens.call_count,2)
        self.assertTrue(m.power_on.instate(["disabled"]))
        self.assertEqual(verify.keys, [])
        self.assertEqual(wake.events.count(("dtr",True)),2)
        self.assertIn("1.5K-FA status verified",m.control_note.cget("text"))

    def test_taurus_76_byte_replies_reach_the_live_dashboard(self):
        m = self.m
        m.port.set("/dev/cu.test")
        for wire, model in ((b"15T", "1.5K-Taurus"), (b"10T", "1.0K-Taurus")):
            with self.subTest(model=model):
                self.amp.data = EXAMPLE.replace(b"20K", wire)
                m.connect.invoke()
                self.wait_for(lambda: m.latest and m.status_history.count >= 2)
                self.assertEqual(m.values[0].cget("text"), model)
                self.assertEqual(m.latest[1:3], ("Standby", "RX"))
                self.assertEqual(m.status_history.latest().frame,
                                 frame(self.amp.data)[:-2] + b",\r\n")
                self.assertNotIn("Parser: REJECTED", m.status_history.report())
                if wire == b"10T":
                    self.assertTrue(m.controls["operate"].instate(["disabled"]))
                    self.assertTrue(m.controls["tune"].instate(["disabled"]))
                self.assertEqual(self.amp.keys, [])
                m.connect.invoke()
                self.wait_for(lambda: not m.retired)
                self.assertIsNone(m.latest)
                self.assertTrue(m.controls["operate"].instate(["disabled"]))

    def test_taurus_experimental_and_ambiguous_id_gate(self):
        m=self.m
        for wire,model,eligible in ((b"15T","1.5K-Taurus",True),(b"10T","1.0K-Taurus",True),
                                  (b"10K","1.0K-Taurus?",False)):
            self.amp.data=EXAMPLE.replace(b"20K",wire)
            # Exercise the standard 75-byte variant and the existing wake limits.
            self.amp.write=lambda packet: self._taurus_reply(packet)
            m.connect.invoke()
            self.wait_for(lambda: m.latest is not None and m.latest[0]==model)
            m.connect.invoke()
            self.wait_for(lambda: not m.retired)
            self.assertEqual(not m.power_on.instate(["disabled"]),eligible)
            with patch("live_amp.open_woken_endpoint") as wake:
                with patch("live_amp.messagebox.askyesno",return_value=False) as confirm:
                    m.power_on.invoke()
                    if eligible:
                        self.assertIn("experimental",confirm.call_args.args[1])
                    else:
                        confirm.assert_not_called()
                wake.assert_not_called()

    def _taurus_reply(self, packet):
        if packet==REQUEST:
            self.amp.reply=frame(self.amp.data)
        elif packet==LCD_REQUEST:
            self.amp.reply=self.amp.screen
        else:
            self.amp.keys.append(packet)
        return len(packet)

    def test_power_on_cancel_or_port_change_no_wake(self):
        m = self.m
        m.connect.invoke()
        self.wait_for(lambda: m.latest is not None)
        m.connect.invoke()
        self.wait_for(lambda: not m.retired)
        self.assertFalse(m.power_on.instate(["disabled"]))
        with patch("live_amp.open_woken_endpoint") as wake:
            with patch("live_amp.messagebox.askyesno", return_value=False):
                m.power_on.invoke()
            m.port.set("OTHER")
            self.assertTrue(m.power_on.instate(["disabled"]))
            m.power_on.invoke()
            self.assertNotIn("amp",m.feeds)
            wake.assert_not_called()

    def test_setup_and_navigation_in_real_worker(self):
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.can_press() and menu.screen is not None)
        self.assertEqual(self.amp.keys, [])
        self.assertTrue(self.m.controls["operate"].instate(["disabled"]))
        for key, page in (("set", "SETUP"), ("right", "CAT"), ("left", "ANTENNA")):
            menu.keys[key].invoke()
            menu.keys[key].invoke()
            self.assertTrue(self.m.pending)
            self.wait_for(lambda: menu.can_press() and menu.screen and page in menu.screen.lines[0])
            self.assertIn(page, menu.lcd.get("1.0", "1.end"))
            self.assertEqual(tuple(map(str, menu.lcd.tag_ranges("cursor"))), ("4.1", "4.4"))
        menu.close()
        self.assertEqual([p.hex() for p in self.amp.keys],
                         ["555555011111", "555555011010", "555555010f0f"])
        self.assertFalse(self.m.controls["operate"].instate(["disabled"]))

    def test_alarm_does_not_lock_menu_or_dashboard(self):
        self.amp.data = EXAMPLE.replace(b"N,N", b"W,A")
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.can_press() and menu.screen is not None)
        self.assertEqual(self.m.latest[-1], "W / A")
        self.assertIn("W / A", menu.state_label.cget("text"))
        for action in ("input", "antenna", "band_down", "band_up", "power", "display", "power_off"):
            self.assertFalse(self.m.controls[action].instate(["disabled"]), action)
        for action, page in (("set", "SETUP"), ("right", "CAT"), ("left", "ANTENNA")):
            self.assertFalse(menu.keys[action].instate(["disabled"]), action)
            menu.keys[action].invoke()
            self.wait_for(lambda: menu.can_press() and menu.screen and page in menu.screen.lines[0])
        self.assertEqual([k[4] for k in self.amp.keys], [17, 16, 15])
        self.assertTrue(self.m.controls["operate"].instate(["disabled"]))

    def test_operate_available_with_swr_warning_but_not_alarm(self):
        self.amp.data = EXAMPLE.replace(b"N,N", b"S,N")
        self.m.connect.invoke()
        self.wait_for(lambda: self.m.latest and self.m.latest[-1] == "S / N")
        key = self.m.controls["operate"]
        self.assertFalse(key.instate(["disabled"]))
        with patch("live_amp.messagebox.askyesno", return_value=False) as confirm:
            key.invoke()
            self.assertFalse(self.amp.keys)
            self.assertIn("antenna SWR warning", confirm.call_args.args[1])
        with patch("live_amp.messagebox.askyesno", return_value=True):
            key.invoke()
            self.wait_for(lambda: self.m.latest[1] == "Operate" and not self.m.pending)
        self.assertEqual(self.amp.keys, [bytes.fromhex("555555010D0D")])
        self.assertEqual(self.m.latest[-1], "S / N")
        self.assertIn("Antenna SWR warning", self.m.warning_description.cget("text"))
        self.m.controls["standby"].invoke()
        self.wait_for(lambda: self.m.latest[1] == "Standby" and not self.m.pending)
        self.amp.data = self.amp.data.replace(b"S,N", b"S,S")
        self.wait_for(lambda: self.m.latest[-1] == "S / S")
        self.assertTrue(key.instate(["disabled"]))

    def test_raw_status_settings_and_descriptions_follow_fresh_frames(self):
        self.amp.data = EXAMPLE.replace(b"N,N", b"S,N")
        self.m.connect.invoke()
        self.wait_for(lambda: self.m.latest and self.m.latest[-1]=="S / N")
        self.assertIn("Antenna SWR warning (S)", self.m.warning_description.cget("text"))
        self.assertIn("No alarms (N)", self.m.alarm_description.cget("text"))
        self.m.open_status_diagnostics()
        self.assertEqual(self.m.settings_tabs.select(), str(self.m.diagnostics_tab))
        self.assertIs(self.m.status_capture_text.winfo_toplevel(), self.m.settings)
        self.wait_for(lambda: "Warning: S (0x53" in
                      self.m.status_capture_text.get("1.0", "end"))
        text = self.m.status_capture_text.get("1.0", "end")
        self.assertIn("byte offset 67", text)
        self.assertIn("MATCH", text)
        self.assertIn("ATU SWR:", text)
        self.assertIn("Antenna SWR:", text)
        self.amp.data = EXAMPLE
        self.wait_for(lambda: "No warnings (N)" in self.m.warning_description.cget("text") and
                      "Warning: N (0x4E" in self.m.status_capture_text.get("1.0", "end"))
        self.assertIn("Antenna SWR warning", self.m.status_history.report())
        self.assertEqual(self.amp.keys, [])
        self.m.disconnected("Offline")
        self.wait_for(lambda: "Disconnected" in self.m.status_capture_heading.cget("text"))
        self.assertEqual(self.m.warning_description.cget("text"), "Warning: —")
        self.assertIn("Raw HEX", self.m.status_capture_text.get("1.0", "end"))
        self.m.close_status_diagnostics()

    def test_lcd_light_buttons_with_amp_menu_open(self):
        m = self.m
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.can_press() and menu.screen is not None)
        m.open_settings(m.front_panel_tab)
        for key, label in (("light_on", "ON"), ("light_off", "OFF")):
            button = m.controls[key]
            self.wait_for(button.winfo_ismapped)
            self.assertFalse(button.instate(["disabled"]))
            button.invoke()
            button.invoke()
            self.assertTrue(m.pending)
            self.assertIn(label, m.backlight_note.cget("text"))
            self.wait_for(lambda: not m.pending)
            self.assertIn(label + " acknowledged", m.backlight_note.cget("text"))
            self.assertTrue(m.backlight_note.winfo_ismapped())
            self.assertIs(m.menu, menu)
        self.assertEqual([key.hex() for key in self.amp.keys], ["555555018282", "555555018383"])
        self.assertTrue(m.controls["operate"].instate(["disabled"]))
        self.amp.data = self.amp.data.replace(b"S,R", b"O,T")
        self.wait_for(lambda: m.latest[2] == "TX")
        for key in ("light_on", "light_off"):
            self.assertTrue(m.controls[key].instate(["disabled"]))
            m.controls[key].invoke()
        self.assertIn("RX", m.backlight_note.cget("text"))
        self.assertEqual(len(self.amp.keys), 2)

    def test_lcd_missing_reply_keeps_live_status_and_no_repeat(self):
        m = self.m
        self.assertTrue(m.controls["light_on"].instate(["disabled"]))
        self.amp.data = self.amp.data.replace(b"S,R", b"O,R")
        self.amp.no_light_ack = True
        m.connect.invoke()
        self.wait_for(lambda: m.latest)
        m.controls["light_on"].invoke()
        self.wait_for(lambda: not m.pending)
        self.assertIsNotNone(m.latest)
        self.assertIn("ON unconfirmed", m.backlight_note.cget("text"))
        self.assertFalse(self.amp.closed)
        self.amp.no_light_ack = False
        m.controls["light_off"].invoke()
        self.wait_for(lambda: not m.pending)
        self.assertIn("OFF acknowledged", m.backlight_note.cget("text"))
        self.assertEqual([k.hex() for k in self.amp.keys], ["555555018282", "555555018383"])
        m.connect.invoke()
        self.assertNotIn("acknowledged", m.backlight_note.cget("text"))

    def test_lcd_menu_shortcut_does_not_press_setup_or_change_brightness(self):
        m = self.m
        m.connect.invoke()
        self.wait_for(lambda: m.latest)
        m.open_settings(m.front_panel_tab)
        m.backlight_menu.invoke()
        self.assertIsNotNone(m.menu)
        self.wait_for(m.menu.can_press)
        self.assertEqual(m.settings.state(), "withdrawn")
        self.assertIn("DISPLAY", m.menu.feedback.cget("text"))
        self.assertEqual(self.amp.keys, [])

    def test_direct_tune_on_usb_no_confirmation_and_no_duplicate_while_pending(self):
        m = self.m
        m.connect.invoke()
        self.wait_for(lambda: m.latest)
        button = m.controls["tune"]
        self.assertFalse(button.instate(["disabled"]))
        self.assertIn("ready", m.tune_hint.cget("text"))
        with patch("live_amp.webbrowser.open") as browser, patch(
                "live_amp.messagebox.askyesno") as confirm, patch("live_amp.messagebox.showinfo") as info:
            button.invoke()
            self.assertTrue(m.pending)
            button.invoke()
            self.wait_for(lambda: not m.pending)
            browser.assert_not_called()
            confirm.assert_not_called()
            info.assert_not_called()
        self.assertIn("TUNE acknowledged", m.control_note.cget("text"))
        self.assertEqual(self.amp.keys, [bytes.fromhex("55 55 55 01 09 09")])
        self.wait_for(lambda: self.amp.reads > 0)

    def test_2k_standby_1t_warning_direct_key_and_led(self):
        self.amp.data = EXAMPLE.replace(b"1a", b"1t").replace(b"N,N", b"S,N")
        self.amp.light_on_tune = True
        m = self.m
        m.connect.invoke()
        self.wait_for(lambda: m.latest)
        key = m.controls["tune"]
        with patch("live_amp.messagebox.askyesno") as confirm, patch("live_amp.messagebox.showinfo") as info:
            key.invoke()
            self.wait_for(lambda: m.tune_lit and not m.pending)
            self.assertEqual(m.latest[-1], "S / N")
            self.assertIn("TUNE light ON", m.tune_hint.cget("text"))
            self.assertFalse(key.instate(["disabled"]))
            key.invoke()
            self.wait_for(lambda: len(self.amp.keys) == 2 and not m.pending)
            confirm.assert_not_called()
            info.assert_not_called()
        self.assertEqual([k.hex() for k in self.amp.keys], ["555555010909", "555555010909"])
        self.amp.screen = screen_frame("Standby")
        self.wait_for(lambda: m.tune_lit is False)
        self.assertEqual(m.control_note.cget("text"), "TUNE light OFF")

    def test_ack_does_not_imply_lamp_or_generate_warning(self):
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.can_press() and menu.screen is not None)
        with patch("live_amp.messagebox.askyesno") as confirm, patch("live_amp.messagebox.showinfo") as info:
            menu.auto_tune.invoke()
            self.wait_for(lambda: not self.m.pending)
            self.assertEqual(menu.feedback.cget("text"), "TUNE acknowledged")
            confirm.assert_not_called()
            info.assert_not_called()
        self.assertFalse(self.m.tune_lit)
        self.assertEqual(self.amp.keys, [bytes.fromhex("555555010909")])

    def test_direct_tune_from_dashboard_with_lcd_open(self):
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.can_press() and menu.screen is not None)
        button = self.m.controls["tune"]
        self.assertFalse(button.instate(["disabled"]))
        with patch("live_amp.messagebox.askyesno") as confirm:
            button.invoke()
            self.wait_for(lambda: not self.m.pending)
            confirm.assert_not_called()
        self.assertEqual([key[4] for key in self.amp.keys], [9])
        self.assertEqual(menu.feedback.cget("text"), "TUNE acknowledged")

    def test_direct_tune_does_not_toggle_bypass_or_send_in_manual_setup(self):
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.can_press() and menu.screen is not None)
        with patch("live_amp.messagebox.showinfo") as info:
            for title in ("SETUP OPTIONS", "MANUAL TUNE", "SET ANTENNAS ON INPUT 1"):
                self.amp.screen = screen_frame(title)
                self.wait_for(lambda: menu.screen and title in menu.screen.lines[0]
                              and menu.auto_tune.instate(["disabled"]))
                menu.auto_tune.invoke()
                self.assertFalse(self.m.pending)
                self.assertFalse(self.amp.keys)
            self.amp.screen = screen_frame("Standby")
            self.wait_for(lambda: menu.screen and "Standby" in menu.screen.lines[0]
                          and not menu.auto_tune.instate(["disabled"]))
            menu.auto_tune.invoke()
            self.wait_for(lambda: not self.m.pending)
            info.assert_not_called()
        self.assertEqual([key[4] for key in self.amp.keys], [9])

    def test_direct_tune_does_not_switch_operate_automatically(self):
        self.amp.data = EXAMPLE.replace(b"S,R", b"O,R")
        self.m.connect.invoke()
        self.wait_for(lambda: self.m.latest)
        button = self.m.controls["tune"]
        self.assertTrue(button.instate(["disabled"]))
        button.invoke()
        self.assertFalse(self.amp.keys)
        self.m.controls["standby"].invoke()
        self.wait_for(lambda: self.m.latest[1] == "Standby" and not self.m.pending)
        button.invoke()
        self.wait_for(lambda: not self.m.pending)
        self.assertEqual([key[4] for key in self.amp.keys], [13, 9])

    def test_closed_viewer_does_not_turn_setup_into_auto_tune(self):
        self.amp.screen = screen_frame("SET ANTENNAS ON INPUT 1")
        menu = self.connect_and_open()
        self.wait_for(menu.can_bypass)
        menu.close()
        self.m.controls["tune"].invoke()
        self.wait_for(lambda: not self.m.pending)
        self.assertIn("Exit SET", self.m.control_note.cget("text"))
        self.assertFalse(self.amp.keys)

    def test_lcd_read_failure_does_not_warn_and_tx_still_blocks_tune(self):
        self.amp.screen = self.amp.screen[:-1]+b"\0"
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.failed and not menu.auto_tune.instate(["disabled"]))
        with patch("live_amp.messagebox.askyesno") as confirm, patch("live_amp.messagebox.showinfo") as info:
            menu.auto_tune.invoke()
            self.wait_for(lambda: not self.m.pending, timeout=5)
            confirm.assert_not_called()
            info.assert_not_called()
        self.assertEqual([key[4] for key in self.amp.keys], [9])
        self.amp.data = EXAMPLE.replace(b"S,R", b"S,T")
        self.wait_for(lambda: self.m.latest[2]=="TX")
        self.assertTrue(menu.auto_tune.instate(["disabled"]))
        self.assertTrue(self.m.controls["tune"].instate(["disabled"]))

    def test_bypass_is_a_deliberate_menu_press(self):
        self.amp.data = EXAMPLE.replace(b"1a", b"1b")
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.can_press() and menu.screen is not None)
        with patch("live_amp.messagebox.showinfo") as info:
            self.assertTrue(self.m.controls["tune"].instate(["disabled"]))
            self.m.controls["tune"].invoke()
            info.assert_not_called()
            self.assertFalse(self.amp.keys)
        self.assertTrue(menu.keys["atu_bypass"].instate(["disabled"]))
        self.amp.screen = screen_frame("SET ANTENNAS ON INPUT 1")
        self.wait_for(menu.can_bypass)
        with patch("live_amp.messagebox.askyesno", return_value=True) as confirm:
            menu.keys["atu_bypass"].invoke()
            self.wait_for(menu.can_press)
            self.assertIn("ANTENNA", confirm.call_args.args[1])
        self.assertEqual(self.amp.keys, [bytes.fromhex("55 55 55 01 09 09")])
        self.assertIn("marker", menu.feedback.cget("text"))
        menu.close()
        self.assertIn("bypassed", self.m.tune_hint.cget("text"))

    def test_tune_rechecks_selected_antenna_at_the_port(self):
        self.m.connect.invoke()
        self.wait_for(lambda: self.m.latest)
        with patch("live_amp.messagebox.askyesno", return_value=True):
            self.amp.data = EXAMPLE.replace(b"1a", b"2a")
            self.m.controls["tune"].invoke()
            self.wait_for(lambda: self.m.latest[7] == "2" and not self.m.pending)
        self.assertFalse(self.amp.keys)
        self.assertIn("changed", self.m.control_note.cget("text"))

    def test_wide_power_and_stacked_swr_in_all_layouts(self):
        m = self.m
        self.amp.data = (EXAMPLE.replace(b"S,R", b"O,T").replace(b"00,1a,0r,L", b"09,1t,0r,H")
                         .replace(b"0000, 0.00, 0.00, 0.0, 0.0", b"1200, 1.12, 3.14,48.1,27.6"))
        m.connect.invoke()
        self.wait_for(lambda: m.latest and m.latest[2] == "TX")
        for layout in ("Analogue", "Segmented bars", "RAG fade"):
            m.appearance.layout = layout
            with patch("live_amp.save_appearance"):
                m.apply_appearance()
            self.root.update()
            rf, atu, voltage, current, antenna, temp = m.meters
            self.assertEqual(len(m.samples.peaks(time.monotonic())), 6)
            self.assertEqual([v.reading.readout for v in (rf, atu, voltage, current)],
                             ["1200 W", "1.12", "48.1 V", "27.6 A"])
            self.assertEqual(temp.reading.value, 33)
            self.assertEqual(antenna.reading.readout, "3.14")
            self.assertEqual(antenna.winfo_x(), atu.winfo_x())
            self.assertEqual(antenna.winfo_width(), atu.winfo_width())
            self.assertLess(antenna.winfo_y(), atu.winfo_y())
            self.assertLessEqual(abs(antenna.winfo_height()-atu.winfo_height()), 2)
            self.assertTrue(antenna.find_withtag("swr-track"))
            self.assertTrue(atu.find_withtag("swr-track"))
            self.assertEqual(m.values[10].cget("text"), "1.12")
            self.assertEqual(m.values[12].cget("text"), "48.1")
            self.assertEqual(m.values[15].cget("text"), "N / N")
            labels = [w.cget("text") for w in m.values[10].master.winfo_children() if "text" in w.keys()]
            self.assertNotIn("ANT SWR", labels)
            self.assertNotIn("3.14", labels)
            self.assertEqual(rf.winfo_x(), voltage.winfo_x())
            self.assertEqual(rf.winfo_x()+rf.winfo_width(), current.winfo_x()+current.winfo_width())
            self.assertEqual(atu.winfo_x(), temp.winfo_x())
            self.assertEqual(atu.winfo_width(), temp.winfo_width())
            self.assertGreaterEqual(rf.winfo_width(), 2*atu.winfo_width()-2)
            self.assertAlmostEqual(rf.position, .5)
            if layout == "Analogue":
                self.assertGreater(rf._point(1)[0]-rf._point(0)[0], rf.winfo_width()*.75)
                self.assertAlmostEqual(rf._point(.5)[0], rf.winfo_width()/2)
            elif layout == "Segmented bars":
                self.assertEqual(len(rf.segments), 60)
                self.assertEqual(rf.bar_states.count(1), 30)
            else:
                self.assertEqual(len(rf.fade_segments), 80)
            self.assertEqual(self.amp.keys, [])

    def test_every_2k_level_on_both_layouts_in_all_rf_modes(self):
        m = self.m
        raw = list(DEMO_STATUS)
        raw[0] = "2K-FA"
        for layout in ("Analogue", "Segmented bars"):
            m.appearance.layout = layout
            m.motion.set("Instant (no animation)")
            m.rf_mode.set("Instant")
            with patch("live_amp.save_appearance"):
                m.apply_appearance()
            meter = m.meters[0]
            for level, label, full in (("H", "MAX", 2400), ("L", "LOW", 600),
                                       ("M", "MID", 1200), ("H", "MAX", 2400)):
                raw[5] = level
                previous_surface = meter.photo
                for value in (full, full//2):
                    raw[4] = str(value)
                    m.display(tuple(raw), "")
                    self.assertEqual(m.values[5].cget("text"), label)
                    self.assertEqual(meter.reading.readout, f"{value} W")
                    self.assertEqual(meter.position, value/full)
                    self.assertEqual(meter.reading.ticks[-1], full)
                    self.assertFalse(meter.reading.note)
                    self.assertIsNot(previous_surface, meter.photo)
                self.assertEqual(m.samples.peaks(time.monotonic())[0], full)
                self.assertEqual(len(m.samples.power), 2)
                for mode, expected in (("AVG (samples)", full*3//4), ("PEP proxy (sample peak)", full)):
                    m.rf_mode.set(mode)
                    m.refresh_meters()
                    self.assertEqual(meter.reading.readout, f"{expected} W")
                    self.assertEqual(meter.position, expected/full)
                m.rf_mode.set("Instant")
            m.display(None, "Offline")

    def test_bad_lcd_leaves_navigation_and_recovers_automatically(self):
        self.amp.screen = self.amp.screen[:-1]+b"\0"
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.failed)
        self.assertTrue(menu.can_press())
        self.assertFalse(menu.can_bypass())
        self.assertEqual(self.m.latest[0], "2K-FA")
        menu.keys["set"].invoke()
        self.wait_for(lambda: len(self.amp.keys) == 1 and not self.m.pending)
        self.wait_for(lambda: not menu.failed and menu.screen and "SETUP" in menu.screen.lines[0])
        self.assertIn("SETUP", menu.lcd.get("1.0", "1.end"))
        self.m.disconnected("Offline")
        self.assertIsNone(self.m.menu)
        self.assertFalse(menu.winfo_exists())

    def test_change_to_tx_after_render_blocks_key(self):
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.can_press() and menu.screen is not None)
        self.amp.data = EXAMPLE.replace(b"S,R", b"O,T")
        menu.keys["set"].invoke()
        self.wait_for(lambda: self.m.latest[2] == "TX" and not self.m.pending)
        self.assertFalse(self.amp.keys)
        self.assertFalse(menu.can_press())

    def test_wrong_ack_closes_session_without_resend(self):
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.can_press() and menu.screen is not None)
        self.amp.bad_ack = True
        menu.keys["set"].invoke()
        self.wait_for(lambda: self.m.menu is None)
        self.assertEqual(len(self.amp.keys), 1)
        self.assertIn("uncertain", self.m.status.cget("text"))
        self.assertTrue(self.amp.closed)

    def test_animation_returns_slowly_and_numbers_change_at_once(self):
        m = self.m
        for layout in ("Analogue", "Segmented bars"):
            m.appearance.layout = layout
            with patch("live_amp.save_appearance"):
                m.apply_appearance()
            initial = list(DEMO_STATUS)
            initial[5] = "H"
            m.display(tuple(initial), "")
            reading = initial.copy()
            reading[4] = "1300"
            meter = m.meters[0]
            static = meter.find_withtag("surface")
            marker = meter.find_withtag("needle")
            original = meter.position
            m.display(tuple(reading), "")
            self.assertEqual(m.values[4].cget("text"), "1300")
            self.assertEqual(meter.itemcget("readout", "text"), "1300 W")
            start, _, target, _ = meter.motion
            meter.advance(start+.08)
            self.assertGreater(meter.position, original)
            self.assertLess(meter.position, target)
            meter.advance(start+.25)
            self.assertEqual(meter.position, target)
            self.assertEqual(meter.find_withtag("surface"), static)
            self.assertEqual(meter.find_withtag("needle"), marker)
            self.assertEqual(len(m.samples.power), 2)
            m.display(tuple(initial), "")
            self.assertIsNotNone(m.animation)
            reading[2], reading[4] = "RX", "0"
            reading[10:14] = ("0.00", "0.00", "0.0", "0.0")
            before = [g.position for g in m.meters[:-1]]
            m.display(tuple(reading), "")
            self.assertEqual(m.values[2].cget("text"), "RX")
            self.assertEqual(meter.itemcget("readout", "text"), "0 W")
            self.assertEqual(m.meters[1].itemcget("readout", "text"), "—")
            self.assertEqual(m.meters[-1].reading.value, 42)
            self.assertIsNone(m.meters[-1].motion)
            self.assertIsNotNone(m.animation)
            self.assertFalse(m.samples.power)
            start, _, _, duration = meter.motion
            self.assertEqual(duration, 1.2)
            for g, original in zip(m.meters[:-1], before):
                self.assertEqual(g.position, original)
                self.assertTrue(g.advance(start + .6))
                self.assertAlmostEqual(g.position, original/2, places=5)
            m.display(tuple(reading), "")
            self.assertEqual(meter.motion[0], start)
            for g in m.meters[:-1]:
                self.assertFalse(g.advance(start + 1.25))
            self.assertEqual(meter.position, 0)
            for g in m.meters[1:-1]:
                self.assertIsNone(g.position)
                self.assertFalse(g.find_withtag("needle"))
            m.display(None, "Offline")
            self.assertFalse(meter.find_withtag("needle"))
            self.assertIsNone(meter.position)

    def test_2k_release_modes_rekey_alarm_and_disconnect(self):
        m = self.m
        tx = list(DEMO_STATUS)
        tx[0], tx[4], tx[5] = "2K-FA", "900", "M"
        rx = tx.copy()
        rx[2], rx[4] = "RX", "0"
        rx[10:14] = ("0.00", "0.00", "0.0", "0.0")
        rf = m.meters[0]
        for mode in ("Instant", "AVG (samples)", "PEP proxy (sample peak)"):
            m.rf_mode.set(mode)
            m.motion.set("Balanced (30 FPS)")
            m.return_time.set("Slow (2 s)")
            with patch("live_amp.save_appearance"):
                m.change_display()
            m.display(tuple(tx), "")
            m.display(tuple(rx), "")
            self.assertEqual(rf.motion[3], 2)
            self.assertEqual(rf.reading.readout, "0 W")
            rf.advance(rf.motion[0]+.5)
            self.assertTrue(0 < rf.position < .75)
            m.display(tuple(tx), "")
            self.assertIsNone(rf.motion)
            self.assertEqual(rf.position, .75)
            self.assertEqual(rf.reading.readout, "900 W")
            m.display(tuple(rx), "")
            m.display(tuple(rx[:-1]+["N / S"]), "")
            self.assertIsNone(m.animation)
            self.assertEqual(rf.position, 0)
            self.assertFalse(m.meters[1].find_withtag("needle"))
            m.display(tuple(tx), "")
            m.display(tuple(rx), "")
            m.display(None, "Offline")
            self.assertIsNone(m.animation)
            self.assertIsNone(rf.position)
        for motion, timing in (("Instant (no animation)", "Slow (2 s)"), ("Smooth (60 FPS)", "Instant")):
            m.motion.set(motion)
            m.return_time.set(timing)
            with patch("live_amp.save_appearance"):
                m.change_display()
            m.display(tuple(tx), "")
            m.display(tuple(rx), "")
            self.assertEqual(rf.position, 0)
            self.assertIsNone(m.animation)

    def test_instant_mode_and_preview(self):
        m = self.m
        m.motion.set("Instant (no animation)")
        with patch("live_amp.save_appearance") as saved:
            m.change_display()
            self.assertEqual(saved.call_args.args[0].motion, m.motion.get())
        m.demo_button.invoke()
        self.assertIsNone(m.latest)
        self.assertTrue(m.menu_button.instate(["disabled"]))
        first = m.meters[0].position
        self.wait_for(lambda: m.meters[0].position != first)
        self.assertIsNone(m.animation)
        self.assertFalse(m.samples.power)
        self.assertFalse(self.amp.keys)

    def test_offline_preview_every_supported_face_without_control_or_history(self):
        m = self.m
        m.demo_button.invoke()
        cases = (("1.3K-FA", (500,1000,1500)), ("1.5K-FA", (500,1000,1600)),
                 ("2K-FA", (600,1200,2400)), ("1.5K-Taurus", (500,1000,1600)),
                 ("1.0K-Taurus", (500,1000)), ("1K-FA", (600,1200)))
        for model, ends in cases:
            m.demo_model.set(model)
            m.set_demo_levels()
            levels = ("HALF","FULL") if len(ends)==2 else ("LOW","MID","MAX")
            self.assertEqual(tuple(m.demo_level.cget("values")),levels)
            for i, end in enumerate(ends):
                m.demo_level.current(i)
                m.refresh_meters()
                self.assertIn(levels[i],m.meter_status.cget("text"))
                self.assertEqual(m.meters[0].reading.ticks[-1],end)
                self.assertIsNone(m.latest)
                self.assertFalse(m.samples.power)
                self.assertFalse(self.amp.keys)
        m.demo_drive_button.invoke()
        self.assertEqual(m.meters[0].reading.title, "RF DRIVE")
        self.assertEqual(m.meters[0].reading.ticks[-1], 200)
        self.assertTrue(m.demo_level.instate(["disabled"]))
        self.assertIsNone(m.meters[3].reading.value)
        with patch("live_amp.math.sin", return_value=0), patch("live_amp.save_appearance"):
            for scale, end in (("100 W",100), ("200 W",200)):
                m.standby_scale.set(scale)
                m.change_display()
                self.assertEqual(m.meters[0].reading.value,40)
                self.assertEqual(m.meters[0].reading.ticks[-1],end)
        m.display(DEMO_STATUS, "")
        self.assertFalse(m.meter_demo.get())
        self.assertTrue(m.demo_drive_button.instate(["disabled"]))
        self.assertTrue(m.demo_level.instate(["disabled"]))
        self.assertTrue(m.demo_model.instate(["disabled"]))
        self.assertEqual(m.meters[0].reading.ticks[-1],1000)

    def test_upper_lower_and_combiner_are_distinct_and_clear_together(self):
        self.amp.data = EXAMPLE.replace(b" 33,  0,  0",b" 44, 42, 37")
        m = self.m
        m.temp_scale.set("°C")
        m.connect.invoke()
        self.wait_for(lambda: m.latest is not None)
        self.assertEqual(m.meters[-1].reading.readout,"44 °C")
        self.assertIn("Lower sink 42°C", m.sink_temperatures.cget("text"))
        self.assertIn("Combiner 37°C", m.sink_temperatures.cget("text"))
        m.disconnected("Offline")
        self.assertEqual(m.sink_temperatures.cget("text"),"")
        self.assertIsNone(m.meters[-1].reading.value)

    def test_standby_scale_updates_without_reconnecting_or_changing_watts(self):
        m = self.m
        m.motion.set("Instant (no animation)")
        self.assertEqual(tuple(m.standby_scale.cget("values")), ("Auto","100 W","200 W"))
        s = list(DEMO_STATUS)
        s[1],s[4] = "Standby","60"
        with patch("live_amp.save_appearance") as saved:
            m.display(tuple(s), "")
            for mode in ("Instant","AVG (samples)","PEP proxy (sample peak)"):
                m.rf_mode.set(mode)
                for scale, expected in (("100 W",.6), ("200 W",.3), ("Auto",.3)):
                    m.standby_scale.set(scale)
                    m.standby_scale.event_generate("<<ComboboxSelected>>")
                    self.root.update()
                    self.assertEqual(saved.call_args.args[0].standby_scale,scale)
                    self.assertEqual(m.meters[0].position,expected)
                    self.assertEqual(m.meters[0].reading.readout,"60 W")
                    self.assertEqual(m.latest,tuple(s))
                    self.assertEqual(m.samples.values(time.monotonic()),(60,60))
            m.standby_scale.set("100 W")
            m.change_display()
            m.display(DEMO_STATUS,"")
            self.assertEqual(m.meters[0].reading.ticks[-1],1000)
            self.assertFalse(self.amp.keys)
