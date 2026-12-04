import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tray_app.audio_control import receiver_connected


def connection(pid, port, status, remote_port=None):
    remote = SimpleNamespace(port=remote_port) if remote_port else ()
    return SimpleNamespace(
        pid=pid,
        laddr=SimpleNamespace(port=port),
        raddr=remote,
        status=status,
    )


class ReceiverConnectionTests(unittest.TestCase):
    @patch('tray_app.audio_control.psutil.net_connections')
    def test_listener_or_stale_audio_process_is_not_connected(self, net_connections):
        net_connections.return_value = [
            connection(10, 7000, 'LISTEN'),
        ]
        self.assertFalse(receiver_connected({10}))

    @patch('tray_app.audio_control.psutil.net_connections')
    def test_established_receiver_control_connection_is_connected(self, net_connections):
        net_connections.return_value = [
            connection(10, 7000, 'ESTABLISHED', 54321),
        ]
        self.assertTrue(receiver_connected({10}))

    @patch('tray_app.audio_control.psutil.net_connections')
    def test_ignores_other_processes_and_ports(self, net_connections):
        net_connections.return_value = [
            connection(11, 7000, 'ESTABLISHED', 54321),
            connection(10, 7001, 'ESTABLISHED', 54321),
        ]
        self.assertFalse(receiver_connected({10}))


if __name__ == '__main__':
    unittest.main()
