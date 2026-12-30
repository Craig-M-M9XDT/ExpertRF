"""Local transport checks. Only a loopback socket and newly created PTYs are used."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
import select
import socket
import unittest
from unittest.mock import patch

from amp_connection import Endpoint, open_endpoint, parse_status, read_status
from legacy_protocol import LEGACY_MODES, parse_legacy_status
from status_diagnostics import StatusHistory
from test_status_frame_matrix import (LEGACY_POLL, POLL, REVISIONS, fixture,
                                      modern_formats, original)


class LocalStatusTests(unittest.TestCase):
    def exchange(self, port, receive, send, packet, legacy=False):
        request = LEGACY_POLL if legacy else POLL

        def respond():
            pending = bytearray()
            while len(pending) < len(request):
                data = receive(len(request) - len(pending))
                self.assertTrue(data, "Connection closed before status request")
                pending.extend(data)
            self.assertEqual(pending, request)
            # Split the checksum and terminator across writes.
            for chunk in (packet[:2], packet[2:-4], packet[-4:-1], packet[-1:]):
                send(chunk)

        trace = StatusHistory("Local replay")
        with ThreadPoolExecutor(max_workers=1) as pool:
            peer = pool.submit(respond)
            status = read_status(port, trace)
            peer.result(timeout=3)
        if legacy:
            self.assertEqual(status, parse_legacy_status(packet))
        else:
            self.assertEqual(status, parse_status(packet))
            self.assertEqual(trace.latest().frame, packet)

    def test_all_modern_status_formats_on_local_lan(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            server.settimeout(3)
            endpoint = Endpoint("LAN", "127.0.0.1")
            with patch("amp_connection.LAN_PORT", server.getsockname()[1]):
                with closing(open_endpoint(endpoint)) as port, server.accept()[0] as peer:
                    peer.settimeout(3)
                    peer.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    for model, extended in modern_formats():
                        with self.subTest(model=model, extended=extended):
                            self.exchange(port, peer.recv, peer.sendall, fixture(model, extended))

    if hasattr(os, "openpty"):
        def test_all_status_formats_on_virtual_serial_ports(self):
            cases = [(fixture(*args), False) for args in modern_formats()]
            cases += [(original(revision), True) for revision in REVISIONS]
            for packet, legacy in cases:
                with self.subTest(header=packet[:8], size=len(packet)):
                    master, slave = os.openpty()
                    try:
                        def receive(n):
                            self.assertTrue(select.select([master], [], [], 3)[0])
                            return os.read(master, n)

                        def send(data):
                            self.assertEqual(os.write(master, data), len(data))

                        endpoint = Endpoint("LEGACY" if legacy else "USB",
                                            os.ttyname(slave), LEGACY_MODES[1])
                        with closing(open_endpoint(endpoint)) as port:
                            self.exchange(port, receive, send, packet, legacy)
                    finally:
                        os.close(slave)
                        os.close(master)


if __name__ == "__main__":
    unittest.main()
