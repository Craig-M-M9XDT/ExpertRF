"""Offline tests of modern SPE internal alarm-history chord. No hardware access."""
import time
import threading
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

import amp_connection as link
from amp_menu import AmpMenu
from live_amp import Monitor
from test_amp_connection import fake_port
from test_amp_menu import screen_frame
from test_live_amp import EXAMPLE, frame

KEY = bytes.fromhex('55 55 55 01 12 12')
ACK = bytes.fromhex('AA AA AA 01 12 12')

def log_screen(empty=False):
    data = bytearray(screen_frame('ALARMS LOG'))
    for row, line in ((3, 'BUFFER EMPTY...' if empty else 'HIGH SWR ANTENNA'),
                      (5, 'CLEAR HISTORY'), (6, '[TUNE] & [OP]')):
        start = 9 + 40 * row
        data[start:start+40] = bytes(ord(c)-32 for c in line.ljust(40))
    data[-2:] = sum(data[7:369]).to_bytes(2, 'little')
    return bytes(data)

class ClearLog(unittest.TestCase):
    def perform(self, port, **kwargs):
        options = dict(cancelled=threading.Event(), model='2K-FA')
        options.update(kwargs)
        return link.perform_control(port, 'clear_alarm_log', threading.Event(), time.monotonic()+2, **options)

    def test_single_chord_confirmed_empty_does_not_mask_warning(self):
        status = frame(EXAMPLE.replace(b'N,N', b'S,N'))
        port = fake_port(log_screen(), status, ACK, status, log_screen(True))
        result, note = self.perform(port)
        self.assertEqual(result[-1], 'S / N')
        self.assertIn('Alarm history empty', note)
        self.assertEqual([c.args[0] for c in port.write.call_args_list],
                         [link.LCD_REQUEST, link.REQUEST, KEY, link.REQUEST, link.LCD_REQUEST])

    def test_all_modern_families_use_same_one_key_and_raw_warning(self):
        for ident, model in ((b"20K", "2K-FA"), (b"13K", "1.3K-FA"), (b"15K", "1.5K-FA"),
                             (b"15T", "1.5K-Taurus"), (b"10T", "1.0K-Taurus")):
            with self.subTest(model=model):
                status = frame(EXAMPLE.replace(b"20K", ident).replace(b"N,N", b"S,N"))
                port = fake_port(log_screen(), status, ACK, status, log_screen(True))
                result, note = self.perform(port, model=model)
                self.assertEqual(result[0], model)
                self.assertEqual(result[-1], "S / N")
                self.assertIn("Alarm history empty", note)
                self.assertEqual([c.args[0] for c in port.write.call_args_list],
                                 [link.LCD_REQUEST, link.REQUEST, KEY, link.REQUEST, link.LCD_REQUEST])
                self.assertTrue(link.control_allowed("clear_alarm_log", result))
                for replacement in (b"O,R", b"S,T"):
                    other=link.parse_status(frame(EXAMPLE.replace(b"20K", ident).replace(b"S,R", replacement)))
                    self.assertFalse(link.control_allowed("clear_alarm_log", other))
                alarm=link.parse_status(frame(EXAMPLE.replace(b"20K", ident).replace(b"N,N", b"S,A")))
                self.assertFalse(link.control_allowed("clear_alarm_log", alarm))

    def test_unverified_and_legacy_models_never_receive_chord(self):
        candidate=link.parse_status(frame(EXAMPLE.replace(b"20K", b"10K")))
        self.assertFalse(link.control_allowed("clear_alarm_log", candidate))
        self.assertFalse(link.control_allowed("set", candidate))
        legacy=list(candidate);legacy[0]="1K-FA"
        self.assertFalse(link.control_allowed("clear_alarm_log", tuple(legacy)))
        port=fake_port(frame(EXAMPLE.replace(b"20K", b"10K")))
        _, note=self.perform(port, model=candidate[0])
        self.assertIn("no key sent", note)
        self.assertEqual([c.args[0] for c in port.write.call_args_list], [link.REQUEST])

    def test_pk5_navigation_only_not_rf_enable(self):
        status=link.parse_status(frame(EXAMPLE.replace(b"20K", b"10T")))
        for action in ("set", "left", "right", "clear_alarm_log"):
            self.assertTrue(link.control_allowed(action,status))
        for action in ("operate", "tune", "atu_bypass", "power_off", "input", "antenna", "light_on"):
            self.assertFalse(link.control_allowed(action,status))

    def test_wrong_page_and_active_alarm_no_key(self):
        for lcd, status in ((screen_frame('SETUP'), EXAMPLE),
                            (screen_frame('ALARMS LOG'), EXAMPLE),
                            (log_screen(), EXAMPLE.replace(b'N,N', b'S,A')),
                            (log_screen(), EXAMPLE.replace(b'20K,S,R', b'20K,O,R')),
                            (log_screen(), EXAMPLE.replace(b'20K,S,R', b'20K,S,T')),
                            (log_screen(), EXAMPLE.replace(b'20K', b'13K'))):
            with self.subTest(status=status, lcd=lcd[:20]):
                port = fake_port(lcd, frame(status))
                self.perform(port)
                self.assertEqual([c.args[0] for c in port.write.call_args_list], [link.LCD_REQUEST, link.REQUEST])

    def test_no_menu_context(self):
        port = fake_port(frame(EXAMPLE))
        _, note = self.perform(port, cancelled=None)
        self.assertIn('no key sent', note)
        self.assertEqual([c.args[0] for c in port.write.call_args_list], [link.REQUEST])

    def test_ack_without_empty_confirmation(self):
        pkt = frame(EXAMPLE)
        port = fake_port(log_screen(), pkt, ACK, pkt, log_screen())
        _, note = self.perform(port)
        self.assertEqual(note, 'Clear log acknowledged • check the amplifier LCD')
        self.assertEqual([c.args[0] for c in port.write.call_args_list].count(KEY), 1)

    def test_wrong_ack_no_retry(self):
        pkt = frame(EXAMPLE)
        port = fake_port(log_screen(), pkt, bytes.fromhex('AA AA AA 01 12 00'), pkt)
        _, note = self.perform(port)
        self.assertIn('unconfirmed', note)
        self.assertEqual([c.args[0] for c in port.write.call_args_list].count(KEY), 1)

    def test_ui_requires_fresh_actual_screen(self):
        menu = SimpleNamespace(can_press=lambda: True, monitor=SimpleNamespace(latest=link.parse_status(frame(EXAMPLE))),
                               physical=SimpleNamespace(get=lambda: False), last_frame=time.monotonic(),
                               screen=link.parse_lcd(log_screen()))
        self.assertTrue(AmpMenu.can_clear_alarm_log(menu))
        menu.last_frame-=2
        self.assertFalse(AmpMenu.can_clear_alarm_log(menu))
        menu.last_frame=time.monotonic()
        menu.physical.get=lambda: True
        self.assertFalse(AmpMenu.can_clear_alarm_log(menu))

    def test_confirmation_required(self):
        menu = SimpleNamespace(can_clear_alarm_log=lambda: True)
        monitor = SimpleNamespace(menu=menu, latest=link.parse_status(frame(EXAMPLE)), pending=None,
                                  legacy_streaming=lambda: False, feeds={'amp': {}}, queue_control=Mock())
        with patch('live_amp.messagebox.askyesno', return_value=False) as confirmation:
            Monitor.request_control(monitor, 'clear_alarm_log', menu)
        confirmation.assert_called_once()
        monitor.queue_control.assert_not_called()
        with patch('live_amp.messagebox.askyesno', return_value=True):
            Monitor.request_control(monitor, 'clear_alarm_log', menu)
        monitor.queue_control.assert_called_once()

if __name__ == '__main__':
    unittest.main()
