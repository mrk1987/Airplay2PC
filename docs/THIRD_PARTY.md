# Third-party code and assets

The original Airplay2PC project and its existing code are by Andreas (mrk1987)
and are licensed under MIT as stated in [LICENSE](../LICENSE). This repository
is a contribution branch based on that project. The Wunderebs copyright notice
applies only to contributions made in this branch; it does not claim ownership
of the upstream idea or pre-existing implementation. The MIT licence does not
change the rights to third-party code, patch context or trademarks.

## Receiver

Airplay2PC uses [openairplay/airplay2-receiver](https://github.com/openairplay/airplay2-receiver),
pinned to `6c343d3679ddb561c61566985acaaf587d0a3bd3`.
That revision has no licence file. The receiver is downloaded separately during
setup and is not bundled in the installer. The patches contain changes to that
receiver, including upstream context; the MIT licence is not a licence grant
for that upstream material. A public GitHub repository does not by itself
grant permission to redistribute or relicense its code.

## Icons

The current logo and tray icon were supplied for Airplay2PC. Older commits
contain third-party AirPlay artwork, which is excluded from the MIT licence
and is no longer used by the app or installer.

AirPlay, Windows and Spotify are trademarks of their respective owners.
Airplay2PC is independent and is not affiliated with or endorsed by those companies.

## Installer dependencies

Setup downloads uv, a managed CPython runtime, Electron, the receiver and Python
packages. Those projects retain their own licences. Downloads of uv, Electron
and the receiver are checked against pinned SHA-256 hashes. The package
requirements include hashes. Electron's archive includes its licence and
Chromium third-party notices.

The Windows runtime is pinned to Electron 39.8.10. Its upstream x64 archive
SHA-256 is recorded in `packaging/build_release.py` and copied into the
generated installer manifest.

The Windows installer includes a CPython 3.12 x64 wheel for netifaces 0.11.0
so setup does not need a C compiler. Its MIT licence is included inside the
wheel and copied beside it as `netifaces-LICENSE.txt`.

uv is available under MIT or Apache-2.0; CPython uses the Python Software
Foundation licence. Their downloaded distributions include their notices.
Other Python package notices are installed under `.venv/Lib/site-packages/`.
