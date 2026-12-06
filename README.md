![Airplay2PC - AirPlay audio on Windows](assets/banner.png)

# Airplay2PC — contribution branch

An AirPlay 2 audio receiver for Windows, built on
[openairplay/airplay2-receiver](https://github.com/openairplay/airplay2-receiver)
and based on the original [mrk1987/Airplay2PC](https://github.com/mrk1987/Airplay2PC)
project.

The original Airplay2PC project, its purpose and existing implementation are by
Andreas (mrk1987). This repository carries that work forward as a contribution
branch for review and proposed upstream changes; it does not claim the original
idea or pre-existing code as Wunderebs's work.

Changes proposed in this branch include moving settings and receiver controls
into Electron, passing saved settings to Electron at startup, and having the
installer provide a checksum-verified Electron runtime. The upstream project
and its existing work remain credited to their original author; see [LICENSE](LICENSE).

## Run

Download the **Windows installer** from [Releases](https://github.com/mrk1987/Airplay2PC/releases/latest)
and run it on Windows x64. Setup needs an internet connection. It installs
for your account and downloads the verified Electron runtime, Python and
receiver. Opening the app shows the Electron player and starts the receiver
automatically. Open Settings in Electron to choose your physical LAN adapter,
manage the receiver, and change other options.

The installer is unsigned, so Windows may show an unknown-publisher warning.
The release includes SHA-256 checksums. No administrator access is required.
If Windows asks about the firewall, allow Python on your private network.

The tray runs quietly in the background; the Electron window is the main
interface for playback, receiver controls and settings. See
[App controls](docs/tray-app.md) for details. For a source checkout, follow
[Setup](docs/setup.md), install Node.js 20+ and run `npm ci` in `electron\`,
then launch `.\packaging\Start-Tray.ps1`.

## Documentation

- [Setup and development](docs/setup.md): source setup and tests.
- [Project layout](docs/development.md): source folders and launch commands.
- [Playback repairs](docs/playback-fixes.md): measured bugs and fixes.
- [Multiroom design](docs/multiroom.md): timing limitations, choices and alternatives.
- [Validation](docs/validation.md): verified results, remaining tests and timing probe usage.
- [Timing development](docs/timing-development.md): experimental implementation and next steps.
- [Building a release](docs/release.md): installer, source package and uninstall.

## Licence

This branch retains the original Airplay2PC MIT license and copyright notice.
The notice for Wunderebs applies only to contributions made in this branch; it
does not replace or claim ownership of the upstream project. The upstream
receiver has no licence file and is downloaded separately during setup.
Third-party code, patch context and trademarks aren't covered by the Airplay2PC
license. See [Third-party notes](docs/THIRD_PARTY.md).

Airplay2PC is not an Apple product and is not affiliated with Apple.
