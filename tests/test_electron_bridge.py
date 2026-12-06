"""Settings bridge behavior used by the Electron interface."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tray_app import electron_bridge


class ElectronBridgeTests(unittest.TestCase):
    def test_read_returns_settings_and_available_adapters(self):
        config = dict(name='PC AirPlay', interface='{lan}', diagnostics=False, output_delay_ms=0)
        with patch.object(electron_bridge.settings, 'interfaces', return_value=[('{lan}', '192.168.1.5', True)]), \
                patch.object(electron_bridge.settings, 'load', return_value=config), \
                patch.object(electron_bridge.settings, 'startup_enabled', return_value=True):
            result = electron_bridge.read_settings()

        self.assertEqual(result['settings'], config)
        self.assertEqual(result['interfaces'], [{'id': '{lan}', 'ip': '192.168.1.5', 'private': True}])
        self.assertTrue(result['startup_enabled'])

    def test_unreadable_saved_settings_are_reported_with_editable_recovery_values(self):
        with patch.object(electron_bridge.settings, 'interfaces', return_value=[('{lan}', '192.168.1.5', True)]), \
                patch.object(electron_bridge.settings, 'load', side_effect=ValueError('Invalid saved settings')), \
                patch.object(electron_bridge.settings, 'startup_enabled', return_value=False):
            result = electron_bridge.read_settings()

        self.assertEqual(result['settings']['interface'], '')
        self.assertEqual(result['settings_error'], 'Invalid saved settings')

    def test_save_validates_before_persisting_and_updates_login_preference(self):
        config = dict(name='Living Room', interface='{lan}', diagnostics=True, output_delay_ms=120)
        with patch.object(electron_bridge.settings, 'save') as save, \
                patch.object(electron_bridge.settings, 'set_startup') as set_startup, \
                patch.object(electron_bridge.settings, 'interfaces', return_value=[]), \
                patch.object(electron_bridge.settings, 'load', return_value=config), \
                patch.object(electron_bridge.settings, 'startup_enabled', return_value=True):
            result = electron_bridge.save_settings({
                'settings': config,
                'startup_enabled': True,
            })

        save.assert_called_once_with(config)
        set_startup.assert_called_once_with(True)
        self.assertEqual(result['settings'], config)

    def test_invalid_settings_are_not_saved(self):
        with patch.object(electron_bridge.settings, 'save') as save:
            with self.assertRaises(ValueError):
                electron_bridge.save_settings({
                    'settings': {'name': '', 'interface': ''},
                    'startup_enabled': False,
                })
        save.assert_not_called()

    def test_invalid_startup_value_is_rejected(self):
        with patch.object(electron_bridge.settings, 'save') as save:
            with self.assertRaises(ValueError):
                electron_bridge.save_settings({
                    'settings': {
                        'name': 'PC AirPlay',
                        'interface': '{lan}',
                        'diagnostics': False,
                        'output_delay_ms': 0,
                    },
                    'startup_enabled': 'yes',
                })
        save.assert_not_called()
