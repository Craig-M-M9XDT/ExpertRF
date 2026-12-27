"""Headless, read-only diagnostics-settings tests; full Tk tests are separate."""
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from pathlib import Path

from amp_connection import parse_status
from live_amp import Monitor
from status_diagnostics import StatusHistory
from test_live_amp import EXAMPLE, frame

class SettingsDiagnostics(unittest.TestCase):
    def make_monitor(self):
        return SimpleNamespace(diagnostics_tab=object(), open_settings=Mock(),
                               settings=Mock(), status_capture_text=Mock(), status_capture_heading=Mock(),
                               copy_status_button=Mock(), export_status_button=Mock(),
                               status_history=StatusHistory('SIMULATED'), status_view_state=None,
                               feeds={'amp': object()}, endpoint=SimpleNamespace(transport='USB'))

    def test_settings_route_and_read_only_capture(self):
        m=self.make_monitor()
        Monitor.open_status_diagnostics(m)
        m.open_settings.assert_called_once_with(m.diagnostics_tab)
        before=frame(EXAMPLE.replace(b'N,N', b'S,N'))
        m.status_history.record(before, parse_status(before))
        Monitor.update_status_diagnostics(m)
        detail=m.status_capture_text.insert.call_args.args[1]
        self.assertIn('Warning: S (0x53', detail)
        self.assertIn('Raw HEX: '+before.hex(' ').upper(), detail)
        self.assertIn('ATU SWR:', detail)
        self.assertIn('Antenna SWR:', detail)
        m.copy_status_button.state.assert_called_with(['!disabled'])
        m.export_status_button.state.assert_called_with(['!disabled'])
        Monitor.copy_status_capture(m)
        m.settings.clipboard_append.assert_called_once_with(detail)
        m.feeds.clear()
        Monitor.update_status_diagnostics(m)
        self.assertIn('Disconnected', m.status_capture_heading.configure.call_args.kwargs['text'])
        self.assertEqual(m.status_capture_text.insert.call_args.args[1],detail)
        self.assertEqual(m.status_history.snapshot()[1],1)
        with TemporaryDirectory() as d:
            path=Path(d)/'report.txt'
            with patch('live_amp.filedialog.asksaveasfilename',return_value=str(path)) as save, patch('live_amp.messagebox.showinfo'):
                Monitor.export_status_report(m)
            self.assertIs(save.call_args.kwargs['parent'],m.settings)
            self.assertEqual(path.read_text(encoding="utf-8"),m.status_history.report())

    def test_empty_view_disabled_and_rejected_frames_visible(self):
        m=self.make_monitor()
        Monitor.update_status_diagnostics(m)
        m.copy_status_button.state.assert_called_with(['disabled'])
        m.export_status_button.state.assert_called_with(['disabled'])
        m.status_history.record(b'\xAA',error='No complete reply')
        Monitor.update_status_diagnostics(m)
        self.assertIn('REJECTED',m.status_capture_text.insert.call_args.args[1])
        self.assertIn('not trusted',m.status_capture_text.insert.call_args.args[1])
        m.export_status_button.state.assert_called_with(['!disabled'])

if __name__=='__main__':unittest.main()
