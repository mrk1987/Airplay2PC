"""Small JSON bridge for the Electron player to Windows Core Audio."""
import json
import os
import sys
from pathlib import Path

import psutil
from pycaw.constants import AudioSessionState
from pycaw.pycaw import AudioUtilities


def receiver_ids():
    status = Path(os.environ.get('AIRPLAY_ROOT', Path(__file__).resolve().parents[1])) / 'runtime' / 'tray-status.json'
    try:
        pid = json.loads(status.read_text(encoding='utf-8')).get('receiver_pid')
        if not pid:
            return set()
        return {pid, *(child.pid for child in psutil.Process(pid).children(recursive=True))}
    except (OSError, ValueError, psutil.Error):
        return set()


def receiver_connected(ids):
    if not ids:
        return False
    return any(
        connection.pid in ids
        and connection.laddr.port == 7000
        and connection.status == psutil.CONN_ESTABLISHED
        and connection.raddr
        for connection in psutil.net_connections(kind='tcp')
    )


def session(ids):
    for candidate in AudioUtilities.GetAllSessions():
        process = candidate.Process
        if process is not None and process.pid in ids:
            return candidate
    return None


def main():
    ids = receiver_ids()
    connection_error = None
    try:
        connected = receiver_connected(ids)
    except (OSError, psutil.Error) as error:
        connected = False
        connection_error = str(error)
    candidate = session(ids)
    if candidate is None:
        result = {'available': False, 'connected': connected}
        if connection_error:
            result['connection_error'] = connection_error
        print(json.dumps(result))
        return
    volume = candidate.SimpleAudioVolume
    command = sys.argv[1] if len(sys.argv) > 1 else 'get'
    if command == 'set-volume':
        volume.SetMasterVolume(max(0.0, min(1.0, float(sys.argv[2]))), None)
    elif command == 'toggle-mute':
        volume.SetMute(not bool(volume.GetMute()), None)
    result = {
        'available': True,
        'connected': connected,
        'volume': volume.GetMasterVolume(),
        'muted': bool(volume.GetMute()),
        'playing': candidate.State == AudioSessionState.Active,
    }
    if connection_error:
        result['connection_error'] = connection_error
    print(json.dumps(result))


if __name__ == '__main__':
    main()
