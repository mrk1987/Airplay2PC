"""JSON settings bridge for the Electron interface."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tray_app import settings


def read_settings():
    interface_error = None
    try:
        available = [
            {'id': guid, 'ip': ip, 'private': private}
            for guid, ip, private in settings.interfaces()
        ]
    except OSError as exc:
        available = []
        interface_error = str(exc)
    settings_error = None
    try:
        config = settings.load()
    except (OSError, ValueError) as exc:
        config = dict(name='PC AirPlay', interface='', diagnostics=False, output_delay_ms=0)
        settings_error = str(exc)
    return {
        'settings': config,
        'interfaces': available,
        'startup_enabled': settings.startup_enabled(),
        'settings_error': settings_error,
        'interface_error': interface_error,
    }


def save_settings(payload):
    if not isinstance(payload, dict):
        raise ValueError('Settings request must be an object.')
    updated = settings.validate(payload.get('settings'))
    startup_enabled = payload.get('startup_enabled')
    if type(startup_enabled) is not bool:
        raise ValueError('Invalid start-at-login setting.')
    settings.save(updated)
    settings.set_startup(startup_enabled)
    return read_settings()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('get', 'save'))
    args = parser.parse_args(argv)
    try:
        if args.action == 'get':
            result = read_settings()
        else:
            result = save_settings(json.loads(sys.stdin.read()))
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
