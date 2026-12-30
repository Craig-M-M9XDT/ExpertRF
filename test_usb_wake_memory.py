from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from amp_connection import Endpoint
from dual_amp import Device
from usb_wake_memory import WakeMemory
from live_amp import Monitor

class WakeMemoryTests(unittest.TestCase):
    def test_restart_and_renumber(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"wake.json"
            inventory=[Device("COM19","SPE-unique","FTDI",0x403,0x6001)]
            scan=lambda:inventory
            WakeMemory(p,scan).remember(Endpoint("USB","COM19"),"2K-FA")
            inventory[:]=[Device("COM20","SPE-unique","FTDI",0x403,0x6001)]
            m=Mock(); m.wake_memory=WakeMemory(p,scan); m.feeds={};m.retired=[]
            m.transport.get.return_value="USB / serial";m.port.get.return_value="COM20";m.connection_guard=None
            Monitor.restore_wake(m,select=True)
            m.port.set.assert_called_once_with("COM20")
            self.assertTrue(Monitor.can_wake(m))
            inventory[:]=[Device("COM20","different","FTDI",0x403,0x6001)]
            Monitor.restore_wake(m)
            self.assertFalse(Monitor.can_wake(m))
    def test_no_ambiguous_or_unverified_identity(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"wake.json"
            inv=[Device("COM19","same","FTDI",0x403,0x6001),Device("COM20","same","FTDI",0x403,0x6001)]
            m=WakeMemory(p,lambda:inv)
            m.remember(Endpoint("USB","COM19"),"2K-FA")
            self.assertFalse(p.exists())
            inv[:]=inv[:1]
            for ep,model in ((Endpoint("LAN","192.168.1.1"),"2K-FA"),(Endpoint("USB","COM19"),"1K-FA")):
                m.remember(ep,model)
                self.assertFalse(p.exists())
