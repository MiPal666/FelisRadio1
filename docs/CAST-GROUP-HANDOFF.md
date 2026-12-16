# Experimental audio-to-group handoff

Baseline: v1.0.1 (38bb2be). No release, receiver deployment or main change.

Observed on real Cast Audio: STOP → select group → PLAY works without a deliberate delay; direct audio-to-group handoff depends on the current group host. The receiver E42F96DE has explicit audio release on SHUTDOWN (external receiver change). The released sender opened the target socket before the source receiver's platform-confirmed STOP.

Experiment: for audio → group, selection reads discovery metadata only. The serialized commit stops the source, then resolves the group UUID afresh, validates identity, connects and LOADs the original AAC stream using E42F96DE. The now-idle source connection is retained until target playback is confirmed so rollback can reuse it. This intentionally does not yet test disconnecting the source socket before LOAD. No fixed addresses, group-wide STOPs, sleeps, receiver changes or forced relaunch retries.

If target connection or LOAD fails, dispose target first, then restore the original stream if the source remains reachable and target cleanup is confirmed. An uncertain source STOP prevents target connection and is not reported as recovered. Cancellation prevents late LOAD/rollback. A previously idle selection stays idle.

## Automated regression
Run from the repository root:
```sh
python3 -m unittest discover -s tests -p 'test_cast.py' -v
python3 -m unittest discover -s tests -p 'test_radio_cast.py' -v
```
The coordinator tests simulate fresh discovery, ordering, host replacement, failed source STOP, target resolve/LOAD/cleanup failure, cancellation before commit or during resolution, and idle handoff. The receiver tests preserve the platform-confirmed STOP and custom receiver contract. Mocks are not evidence of physical audio release.

## Hardware acceptance (Jolla, diagnostics enabled)
- Individual current group host → Music while playing; listen on every available member.
- Individual non-host → Music while playing; listen on every available member.
- Power off the current host and repeat with the new host; do not change network settings.
- Music → individual; individual → individual; phone ↔ individual/group.
- STOP → select Music → PLAY remains functional; idle selection must not start audio.
- During handoff cancel with STOP; target loss/failure must not cause duplicate playback. Restore source only after safe target cleanup.
- Compare initial startup, mute/volume, playback state and no duplicate streams to v1.0.1.

Expected diagnostic ordering for experimental path:
handoff.group_deferred → handoff.begin → stop.confirmed (if source was playing) → handoff.group_connect_after_stop → handoff.group_connected → load.confirmed → handoff.confirmed.
No success claim until actual audio is audible on the expected members. If still failing, investigate whether disconnecting the source socket before target LOAD is necessary; that requires a separately designed reconnect rollback.
