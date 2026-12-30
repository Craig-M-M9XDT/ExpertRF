import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from remote_preferences import RemoteSettings, load_settings, save_settings, preferences_path


class RemotePreferenceTests(unittest.TestCase):
    def test_local_persistence_and_separate_modes(self):
        with TemporaryDirectory() as d, patch("remote_preferences.appearance_path",
                                               return_value=Path(d)/"appearance.json"):
            self.assertNotEqual(preferences_path(True),preferences_path(False))
            single=RemoteSettings.validated("192.168.3.61","8787","192.168.3.218","7388","4002",single=True)
            dual=RemoteSettings.validated("100.64.0.1",8888,"100.64.0.2",4001,4002)
            save_settings(single,True)
            save_settings(dual,False)
            self.assertEqual(load_settings(True),single)
            self.assertEqual(load_settings(False),dual)
            self.assertEqual(single.raw_ports(True),(7388,))
            self.assertEqual(dual.raw_ports(False),(4001,4002))
            self.assertEqual(set(json.loads(preferences_path(True).read_text())),
                             {"host","http_port","peer","amp_a_port","amp_b_port","auto_serve","auto_reconnect","allow_recovery"})

    def test_invalid_fields_do_not_replace_settings(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"remote.json"
            save_settings(RemoteSettings(),False,p)
            initial=p.read_bytes()
            for bad in (RemoteSettings(host="0.0.0.0"),RemoteSettings(peer="8.8.8.8"),
                        RemoteSettings(http_port=4001),RemoteSettings(amp_a_port=4002),
                        RemoteSettings(amp_b_port=65536),RemoteSettings(http_port=True)):
                with self.assertRaises(ValueError):
                    save_settings(bad,False,p)
                self.assertEqual(p.read_bytes(),initial)

    def test_untrusted_and_corrupt_settings_fail_closed(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"remote.json"
            for data in ("{", "null","[]", '{"host":"0.0.0.0"}'):
                p.write_text(data)
                self.assertEqual(load_settings(False,p),RemoteSettings())
            save_settings(RemoteSettings(),False,p)
            obj=json.loads(p.read_text())
            obj.update(control=True,raw_control=True,autostart=True,token="never restore")
            p.write_text(json.dumps(obj))
            restored=load_settings(False,p)
            self.assertEqual(restored,RemoteSettings())
            self.assertFalse(hasattr(restored,"control"))
            self.assertFalse(hasattr(restored,"token"))
