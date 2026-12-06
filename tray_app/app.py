"""Windows tray lifecycle manager; user-facing windows are in Electron."""
import argparse
import base64
import hashlib
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import queue
import sys
import subprocess
import threading
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image
import pystray
from tray_app import settings
from tray_app.controller import Controller
from tray_app.windows import InstanceLock, NamedEvent, set_app_identity


class App:
    def __init__(self, *, show_settings=False, autostart=True, events=None):
        set_app_identity()  # before Tk creates any HWNDs: separate taskbar identity from Python
        self.events = events or {}
        self.root = tk.Tk()
        self.root.withdraw()
        self.actions = queue.Queue()
        self.controller = Controller()
        self.busy = False
        self.pending_action = None
        self.player_process = None
        self.startup_error = ''
        try:
            self.config = settings.load()
        except (ValueError, OSError) as exc:
            logging.exception('Cannot load tray settings')
            self.config = dict(name='PC AirPlay', interface='', diagnostics=False, output_delay_ms=0)
            self.startup_error = str(exc)
        self.icon = pystray.Icon('Airplay2PC', Image.open(ROOT/'assets/icons/Airplay2PC-icon.png'),
                                'Airplay2PC — Stopped', self.menu())
        threading.Thread(target=self.icon.run, daemon=True).start()
        self.root.after(200, self.tick)
        self.schedule_startup(show_settings=show_settings, autostart=autostart)

    def schedule_startup(self, *, show_settings, autostart):
        open_settings = show_settings or not self.config['interface']
        if autostart:
            self.root.after(350, lambda: self.show_audio_controls(show_settings=open_settings))
        elif open_settings:
            self.root.after(350, lambda: self.show_audio_controls(show_settings=True))
        if autostart and self.config['interface']:
            self.root.after(400, lambda: self.run_operation('start'))

    def enqueue(self, action):
        return lambda *_: self.actions.put(action)

    def menu(self):
        item = pystray.MenuItem
        return pystray.Menu(
            item(lambda _: 'Status: '+self.controller.state, None, enabled=False),
            item('Open Airplay2PC', self.enqueue('audio'), default=True),
            item('Settings…', self.enqueue('settings')),
            pystray.Menu.SEPARATOR,
            item('Quit and stop receiver', self.enqueue('quit'), enabled=lambda _: not self.busy))

    def run_operation(self, action):
        if self.busy:
            if self.pending_action != 'quit':
                self.pending_action = action  # latest request wins; Quit cannot be displaced
            return
        self.busy = True
        self.controller.state = 'Stopping' if action in ('stop','quit') else 'Starting'
        self.icon.update_menu()

        def work():
            try:
                if action == 'quit':
                    self.close_audio_controls()
                    self.controller.stop()
                elif action == 'stop':
                    self.controller.stop()
                else:
                    getattr(self.controller, action)(dict(self.config))
                self.actions.put(('complete', action, None))
            except Exception as exc:
                logging.exception('Receiver operation %s failed', action)
                self.controller.state, self.controller.error = 'Failed', str(exc)
                self.actions.put(('complete', action, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def tick(self):
        for action, event in self.events.items():
            if event.wait(0):
                event.reset()
                self.actions.put(action)
        try:
            while True:
                action = self.actions.get_nowait()
                if isinstance(action, tuple):
                    _, operation, error = action
                    self.busy = False
                    if error:
                        self.icon.notify(error, 'Airplay2PC')
                    if operation == 'quit' and not error:
                        self.icon.stop()
                        self.root.destroy()
                        return
                    if self.pending_action:
                        pending, self.pending_action = self.pending_action, None
                        self.actions.put(pending)
                elif action in ('start','stop','restart','quit'):
                    self.run_operation(action)
                elif action == 'settings':
                    self.show_audio_controls(show_settings=True)
                elif action == 'audio':
                    self.show_audio_controls()
                elif action == 'apply-settings':
                    try:
                        self.config = settings.load()
                        self.startup_error = ''
                        if self.config['interface']:
                            action_to_run = 'restart' if self.controller.state == 'Ready' else 'start'
                            self.run_operation(action_to_run)
                        else:
                            self.icon.notify('Choose a LAN interface in Settings to start the receiver.', 'Airplay2PC')
                    except (ValueError, OSError) as exc:
                        logging.exception('Cannot apply Electron settings')
                        self.startup_error = str(exc)
                        self.icon.notify(str(exc), 'Airplay2PC settings')
                self.icon.update_menu()
        except queue.Empty:
            pass
        if not self.busy:
            previous = self.controller.state
            state, error = self.controller.snapshot()
            if state == 'Failed' and previous != 'Failed':
                self.icon.notify(error, 'Airplay2PC receiver stopped')
        self.icon.title = ('Airplay2PC — '+self.controller.state)[:127]
        # Status is text, never just an icon colour. Ready means listener, not synced playback.
        status = dict(state=self.controller.state, error=self.controller.error,
                      receiver_pid=self.controller.process.pid if self.controller.process else None,
                      tray_pid=os.getpid(), busy=self.busy)
        if self.startup_error:
            status['error'] = self.startup_error
        try:
            path = ROOT/'runtime/tray-status.json'
            temporary = path.with_suffix('.tmp')
            temporary.write_text(json.dumps(status), encoding='utf-8')
            temporary.replace(path)
        except PermissionError:
            pass  # a reader may briefly hold the replace target on Windows
        except OSError:
            logging.exception('Cannot write tray status')
        self.root.after(400, self.tick)

    def show_audio_controls(self, show_settings=False):
        player_is_running = self.player_process is not None and self.player_process.poll() is None
        if player_is_running and not show_settings:
            return
        electron = ROOT / 'electron/runtime/electron.exe'
        if not electron.is_file():
            electron = ROOT / 'electron/node_modules/electron/dist/electron.exe'
        if not electron.is_file():
            self.icon.notify(
                'The Electron runtime is missing. Run Setup.ps1 or follow docs/development.md.',
                'Airplay2PC')
            return
        settings_data = base64.urlsafe_b64encode(
            json.dumps(self.config, separators=(',', ':')).encode('utf-8')
        ).decode('ascii')
        command = [str(electron), str(ROOT / 'electron'), '--settings-data=' + settings_data]
        if show_settings:
            command.append('--settings')
        try:
            process = subprocess.Popen(
                command, cwd=ROOT / 'electron',
                creationflags=subprocess.CREATE_NO_WINDOW,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
            if not player_is_running:
                self.player_process = process
        except OSError as exc:
            self.icon.notify(str(exc), 'Airplay2PC')

    def close_audio_controls(self):
        if self.player_process is None or self.player_process.poll() is not None:
            return
        self.player_process.terminate()
        try:
            self.player_process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            logging.warning('Electron player did not close after receiver stop')
            self.player_process.kill()

    def run(self):
        try:
            self.root.mainloop()
        finally:
            self.controller.stop()
            if self.player_process is not None and self.player_process.poll() is None:
                self.player_process.terminate()
            self.icon.stop()
            try:
                (ROOT/'runtime/tray-status.json').write_text(json.dumps(dict(
                    state='Stopped', error='', receiver_pid=None, tray_pid=None, busy=False)), encoding='utf-8')
            except OSError:
                pass


def parse_launch_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--settings', action='store_true')
    parser.add_argument('--autostart', action='store_true', default=True)
    parser.add_argument('--no-autostart', action='store_false', dest='autostart',
                        help='Open the tray without starting the receiver')
    parser.add_argument('--action', choices=('start','stop','restart','quit','settings','apply-settings'))
    return parser.parse_args(argv)


def main():
    args = parse_launch_args()
    runtime = ROOT/'runtime'
    runtime.mkdir(exist_ok=True)
    handler = RotatingFileHandler(runtime/'tray.log', maxBytes=1_000_000, backupCount=2, encoding='utf-8')
    logging.basicConfig(level=logging.INFO, handlers=[handler], format='%(asctime)s %(levelname)s %(message)s')
    identity = hashlib.sha256(str(ROOT).lower().encode()).hexdigest()[:16]
    prefix = 'Local\\Airplay2PC-tray-'+identity
    mutex = InstanceLock(prefix)
    if mutex.already_running:
        try:
            event = NamedEvent(prefix+'-'+(args.action or 'settings'), open_existing=True)
            event.signal()
            event.close()
        finally:
            mutex.close()
        return
    if args.action:
        mutex.close()
        return  # action-only invocation never starts a new receiver or tray
    events = {action: NamedEvent(prefix+'-'+action) for action in
              ('start','stop','restart','quit','settings','apply-settings')}
    try:
        App(show_settings=args.settings, autostart=args.autostart, events=events).run()
    except Exception:
        logging.exception('Tray application failed')
        raise
    finally:
        for event in events.values():
            event.close()
        mutex.close()


if __name__ == '__main__':
    main()
