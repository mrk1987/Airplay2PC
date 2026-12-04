"""Default launch behaviour without opening a window or starting a receiver."""
from pathlib import Path
import base64
import json
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tray_app import app as tray_app
from tray_app.app import App, parse_launch_args


class LaunchTests(unittest.TestCase):
    def app(self, interface):
        app = App.__new__(App)
        app.config = {'interface': interface}
        app.root = SimpleNamespace(after=Mock())
        app.show_audio_controls = Mock()
        app.run_operation = Mock()
        return app

    def run_scheduled(self, app):
        for call in app.root.after.call_args_list:
            call.args[1]()

    def test_normal_launch_defaults_to_start(self):
        self.assertTrue(parse_launch_args([]).autostart)
        self.assertFalse(parse_launch_args(['--no-autostart']).autostart)

    def test_audio_controls_open_on_launch(self):
        app = self.app('{lan}')
        app.schedule_startup(show_settings=False, autostart=True)
        self.run_scheduled(app)
        app.show_audio_controls.assert_called_once_with(show_settings=False)

    def test_audio_controls_stay_closed_without_receiver_autostart(self):
        app = self.app('{lan}')
        app.schedule_startup(show_settings=False, autostart=False)
        self.run_scheduled(app)
        app.show_audio_controls.assert_not_called()

    def test_configured_launch_starts_without_opening_settings(self):
        app = self.app('{lan}')
        app.schedule_startup(show_settings=False, autostart=True)
        self.run_scheduled(app)
        app.run_operation.assert_called_once_with('start')
        app.show_audio_controls.assert_called_once_with(show_settings=False)

    def test_missing_interface_opens_electron_settings_and_waits_for_save_action(self):
        app = self.app('')
        app.schedule_startup(show_settings=False, autostart=True)
        self.run_scheduled(app)
        app.show_audio_controls.assert_called_once_with(show_settings=True)
        app.run_operation.assert_not_called()

    def test_opening_settings_does_not_suppress_default_start(self):
        app = self.app('{lan}')
        app.schedule_startup(show_settings=True, autostart=True)
        self.run_scheduled(app)
        app.show_audio_controls.assert_called_once_with(show_settings=True)
        app.run_operation.assert_called_once_with('start')

    def test_electron_launch_receives_validated_startup_settings(self):
        config = {
            'name': 'Living Room',
            'interface': '{lan}',
            'diagnostics': True,
            'output_delay_ms': 80,
        }
        app = App.__new__(App)
        app.config = config
        app.player_process = None
        app.icon = Mock()
        root = Path('C:/airplay2pc-test')
        executable = root / 'electron/runtime/electron.exe'
        with patch.object(tray_app, 'ROOT', root), \
                patch.object(Path, 'is_file', new=lambda path: path == executable), \
                patch.object(tray_app.subprocess, 'Popen', return_value=SimpleNamespace(poll=lambda: None)) as launch:
            app.show_audio_controls(show_settings=True)

        command = launch.call_args.args[0]
        encoded = base64.urlsafe_b64encode(json.dumps(config, separators=(',', ':')).encode()).decode('ascii')
        self.assertEqual(command[2], '--settings-data=' + encoded)
        self.assertEqual(command[3], '--settings')

    def test_explicit_no_autostart_opens_only_requested_settings(self):
        app = self.app('{lan}')
        app.schedule_startup(show_settings=True, autostart=False)
        self.run_scheduled(app)
        app.show_audio_controls.assert_called_once_with(show_settings=True)
        app.run_operation.assert_not_called()
