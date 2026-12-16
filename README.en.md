# Felis Radio 1 for Sailfish OS

[Český README](README.md)

An unofficial player for the Czech [Radio 1](https://www.radio1.cz/) station,
part of the Felis app family. Developed and tested on Jolla Phone 2026 (aarch64).
Version: **1.0.2** (RPM **1.0.2-1**). Original features were verified
on Jolla Phone 2026 in the preceding build 0.1.0-22.

## Features

- Live playback on the phone or Chromecast, including Cast audio groups.
- Current track information when supplied by the station.
- Volume, mute, cover actions and MPRIS controls, including the lock screen.
- Scrolling long track titles on the active main page; the cover remains static.
- One bounded local stream recovery attempt, and a usable phone output after Cast connection loss.
- Device lists scoped to the current Wi-Fi network.
- English source strings and a Czech translation, selected by the system language.

Radio 1 features alternative music, specialist shows and cultural coverage.
See the station's [own introduction](https://www.radio1.cz/o-radiu-1/).
Felis Radio 1 is not an official Radio 1 product.

## Playback

Select an output and press **Play**. Pause acts as Stop for this live station;
playing again starts at the live edge. Sailfish OS routes local sound to the
speaker or Bluetooth device. Use **Audio output** or **Refresh devices** to find Casts.

The phone and Chromecast must be on mutually reachable networks. The application
uses a custom Google Cast Web Receiver for faster startup of Radio 1's live
stream; the default receiver had a long startup delay in our tests. See the
[official Google Cast documentation](https://developers.google.com/cast/docs/web_receiver).
Returning from an available Cast to the phone stops remote playback.
After connection loss, the Cast may keep playing independently; selecting the
phone cannot stop an unreachable device, but does not block local playback.
Normal application closure attempts to stop remote playback.

Interrupted local playback gets one recovery attempt, bounded to 20 seconds
including the wait for connectivity. If it fails, press Play manually.
Stop or selecting a Cast cancels pending local recovery. Audio and metadata use
network data, including mobile data; the application does not impose a data limit.

Volume follows the selected output and changes only by dragging the slider,
not by tapping its track.

Since version 1.0.2, individual-to-group handoff ends the source receiver
and closes its connection before loading the stream on the group. If handoff
fails, the application attempts to restore the previous output when target
playback can be safely stopped. The fast custom receiver remains in use.

## Build and install

Install the aarch64 RPM using the usual Sailfish OS package installation workflow.
Close the existing instance before upgrading.

Build with Sailfish SDK, target `SailfishOS-5.1.0.11-aarch64.default`. The phone
requires Python 3.11. The prepared `vendor/runtime.zip` is not tracked in Git.
It is selected from the tested 1.0.4 [FelisMusic-SFOS runtime](https://github.com/MiPal666/FelisMusic-SFOS)
using a read-only input archive:

```sh
python3 -B tools/prepare_vendor.py /path/to/FelisMusic-SFOS/vendor/runtime.zip
bash tools/build-rpm.sh
```

If needed, prepare that source runtime using FelisMusic-SFOS's build instructions.
The [dependency manifest](docs/DEPENDENCIES.json) records versions and archive hashes.
The build script runs tests first, then SDK; RPMs are placed in `RPMS/`.
Override SDK path/target with `FELISRADIO1_SFDK` / `FELISRADIO1_SDK_TARGET`.
The SDK compiles the Czech catalogue with Qt 5 `lrelease` during package installation.

## Security maintenance

The obsolete MP3/AAC resolvers were removed. The receiver still receives the
original AAC URL. ICY metadata follows only validated HTTPS redirects and uses a
shared deadline for connected sockets. System DNS itself may not be interruptible.
Playback redirects remain the responsibility of the native audio backend and the
separate receiver.

## Tests and diagnostics

```sh
python3 -B -m unittest discover -s tests
```

Tests use substitute audio and Cast transports. They do not replace Jolla,
Silica UI or real Chromecast verification. Qt integration tests require
`qmlscene-qt5`; some checks use Node.js and Qt Linguist.

On the phone, enable detailed diagnostics when needed:

```sh
umask 077
log=$(mktemp "$HOME/felisradio1.log.XXXXXX")
FELISRADIO1_DIAGNOSTICS=1 sailjail /usr/bin/harbour-felisradio1 > "$log" 2>&1
```

Application diagnostics replace IPv4 addresses and internal object IDs with
process-local aliases; standard interface names are retained. SSIDs, passwords
and stream URL tokens are omitted. Native Qt/GStreamer output (especially
`GST_DEBUG`) is not filtered by this logger; review the full log before sharing.
A previously observed, currently unreproduced **exit 139 on shutdown** remains
open and is included in final phone testing; it is not claimed to be fixed.

## License and credits

Copyright © 2026 Michal Kasík (MiPal), with assistance from Klára (AI).
Application code: **GPL-3.0-or-later**, GNU GPL version 3 or any later version;
see [LICENSE](LICENSE), [COPYRIGHT](COPYRIGHT) and [third-party notices](THIRD_PARTY.md).
Radio 1's name, logo and broadcast remain with their respective rights holders.

Source and issues: <https://github.com/MiPal666/FelisRadio1>.
