# App controls on Windows

Airplay2PC runs in your Windows session. Electron is the user interface for
playback, receiver controls and settings; the tray process supervises the
receiver in the background. There's no Windows service to install and no
administrator access required.

## Install and run

The [release installer](https://github.com/mrk1987/Airplay2PC/releases/latest)
installs the required runtimes and opens the Electron player. For a development checkout, first follow
[Setup](setup.md), then run:

```powershell
uv pip install --python .venv/Scripts/python.exe -r packaging/requirements-tray.txt
cd electron
npm ci
cd ..
.\packaging\Install-Tray.ps1
.\packaging\Start-Tray.ps1
```

The installer creates a per-user Start menu shortcut with the Airplay2PC logo.
Launching the app opens Electron and starts the receiver automatically. If a
LAN interface is missing, Electron Settings opens first; saving settings starts
the receiver. Open Settings from the player's gear button or the tray menu.
Settings preselects a private IPv4 interface only if there is exactly one
candidate; otherwise choose the physical LAN explicitly. Name, interface and
diagnostics are stored locally in ignored `runtime/tray-settings.json`.

## Controls and status

- **Start / Stop / Restart:** receiver lifecycle buttons in Electron Settings.
- **Stopped / Starting / Ready / Stopping / Failed:** shown in Electron Settings
  and in the tray tooltip. Ready means the owned receiver socket is listening,
  not that audio is playing or multiroom synchronisation has been verified.
- **Settings:** receiver name, LAN interface, output delay, diagnostics and login startup.
  Saving applies the new settings and starts or restarts the receiver.
- **Audio controls:** a resizable, translucent player card opens at the lower-right
  of the desktop work area just above the taskbar; open it from the Start menu or
  tray menu.
  Artwork, title, artist/album and playback progress are displayed when the sender
  provides them. The volume slider and mute button control the PC output session.
  Stopping the receiver leaves Electron open so the receiver can be started again;
  Electron exits after its last window is closed.
  Use the title-bar mode button to switch between a compact volume-and-mute
  player and the expanded now-playing card. The mini player shows only the
  volume slider and mute control; drag anywhere on the card outside the controls
  to move the window. Player content stays centered within the window as it is
  resized. In expanded mode, drag the small grip along the bottom
  edge to adjust the height; artwork scales with it. The volume track, thumb,
  connection dot and mute icon scale with the window size.
  Minimize, maximize and close controls remain available in either mode.
  AirPlay transport controls
  (play/pause/skip) are not implemented. This is a floating window, not embedded
  in the taskbar.
- **Electron interface:** the player and receiver settings are implemented in
  `electron/` using Electron, HTML, CSS and JavaScript. Startup settings are
  passed from the validated tray configuration into Electron. Settings and
  Windows Core Audio use narrow Python JSON bridges; metadata and artwork remain
  file-based and local. The installer supplies the pinned Electron runtime, so
  end users do not need Node.js or npm. Source checkouts need Node.js 20+ and
  `npm ci` in `electron/`.
- **Now playing:** metadata is read from AirPlay's binary-plist command messages,
  with a legacy DMAP fallback. It is not recovered by decrypting audio packets;
  audio encryption and the separate now-playing metadata path are distinct.
  Embedded artwork is preferred, validated and reduced to a small local image.
  If it is absent, the Electron player searches Apple's iTunes catalog by title
  and artist, then title alone; it falls back to Deezer, using the same query
  sequence, if Apple is unavailable or has no matching image. Search metadata
  is sent to those services, never audio. Image URLs are restricted to their
  HTTPS artwork hosts, and stale results are discarded if the track changed.
  Provider, image-download and no-match diagnostics are recorded in
  `runtime/artwork-lookup.log`.
  Some senders omit metadata or artwork.
- **Output delay:** 0–2000 ms, in whole milliseconds; positive means later.
  A fixed PCM delay line preserves byte counts and playback speed. Zero is an
  exact pass-through. Saving applies the setting by starting or restarting the receiver;
  pause/flush discards the retained tail
  so old audio is not replayed. The final delayed tail is discarded on Stop.
  Negative values are not offered: advancing playback requires controlled removal
  of existing buffering or shared-clock scheduling. This setting does not fix drift.
  The foreground launcher also accepts `-OutputDelayMs`.
- **Open logs:** available in Electron Settings and opens `runtime/`;
  `receiver.log` is receiver output and `tray.log` is the rotating app log.
  These can contain private protocol/device metadata.
- **Timing diagnostics:** records numeric anchors after the next restart. It
  does not enable experimental synchronisation or record media.
- **Start at login:** opt-in, off for a fresh installation, controlled in Electron
  Settings. Uses the current user's
  Run registry value, starting the tray and receiver with saved settings. Existing
  preferences are preserved. No firewall rules or elevated startup task is created.
- **Quit and stop receiver:** closes the app and its receiver process tree.

The tray is single-instance per workspace. Launching it again opens or focuses
the Electron player; the settings menu item opens or focuses Settings.
It refuses to take over an independently running receiver or an occupied port.
Stop only affects the receiver it started.

## Process ownership

The receiver starts suspended and is assigned to a Windows Job Object before it
can spawn children. Closing that job kills its descendants even if the tray crashes.
Stop first signals a named event; the runner asks the RTSP server to shut down,
allowing mDNS withdrawal. After three seconds, the job closes to ensure cleanup.
The default audio implementation is not patched by the tray app.

Readiness uses a private event signalled by the owned server after checking
`SO_ACCEPTCONN`. This Windows build reports listening TCP sockets as `NONE` in
psutil, so generic TCP status alone is not used as readiness evidence.

## Checks and limitations

Run `.\packaging\Test-Airplay.ps1` after installing the tray requirements and
`npm test` from `electron/` after installing its development dependency. Tests cover real
Job Object cleanup, suspended-start failure, unrelated-process isolation, duplicate
mutexes, cooperative shutdown and settings validation. Actual receiver Start,
Restart and Stop were also checked without sending audio.

The tray menu is intentionally limited to opening the Electron windows and
quitting. Settings, receiver lifecycle actions and logs are managed in Electron.

For an installed release, quit the tray and remove Airplay2PC through Windows'
installed-apps list. Pairings, settings and logs stay in `runtime/`.
For a development checkout, quit the tray, disable Start at login in Electron
Settings, then remove its Start menu shortcut.

For troubleshooting, `pythonw.exe tray_app/app.py --no-autostart` opens the
tray without starting the receiver. Start at login remains opt-in.
