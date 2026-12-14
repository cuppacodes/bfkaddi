# Kaddi engine sound (1.9 TDI)

`make_engine.py` builds a custom GTA V granular engine from a real recording. It writes:

- `resource/bfkaddi/sfx/dlc_bfkaddi/bfkaddi.awc`: six streams, engine/exhaust × accel/decel/idle.
- `resource/bfkaddi/audioconfig/bfkaddi_game.dat151.rel`.
- `resource/bfkaddi/audioconfig/bfkaddi_sounds.dat54.rel`.

`vehicles.meta` points at it with `audioNameHash bfkaddi`.

## Source

`src/vw_19tdi_cc0.mp3` is "vw diesel engine.mp3" by Evilmikie: a VW New Beetle 1.9 TDI, freesound.org/s/448217.
It is CC0 (public domain), so no attribution is required; this credit is a courtesy.

The RPM track of the take:

| Time (s) | What happens |
|---|---|
| 70–75 | Idle, 880 rpm |
| 30.6–34.8 | Steady 1770 rpm |
| 77.9–80.5 | Steady 2400 rpm |
| 80.8–87 | Steady 2155 rpm |
| 48.3–49.2 | Rev to 3980 rpm |
| 89–90.3 | Long fall from 3770 to 950 rpm |

The piece lists at the top of the script splice these into rising (accel), falling (decel) and idle streams. The
pieces meet at matching RPM, and the cuts fall on whole engine cycles.

## Rebuild

1. `pip install numpy scipy soundfile imageio-ffmpeg`
2. Build the CodeWalker wrapper:
   `dotnet build tools/audiobuild -c Release -p:CodeWalkerDir=<CodeWalker clone> -o tools/audiobuild/bin`
3. `python audio/make_engine.py --preview`

The `--preview` flag also writes `build/audio/preview_drive.wav`. It is a rough offline stand-in for the game's
player (idle, two pulls, lift off, idle), so you can hear the grains without starting the game.

## What the game reads

These details were read from vanilla files with CodeWalker:

- **Grains:** one grain is one engine cycle (720° of crank), so its frequency is rpm/120. A grain row holds the
  sample offset, the cycle Hz, the peak |sample|, and a 21-grain moving average of that peak.
- **Loops:** runs of grains the game cycles through while the RPM holds steady.
- **Config:** `bfkaddi_game.dat151.xml` and `bfkaddi_sounds.dat54.xml` are copies of the vanilla Rumpo settings
  with our names swapped in.
- **Turbo:** `bfkaddi_engine` adds the Hauler's diesel turbo whine at -3 dB, pitched higher for a small VNT turbo.
  With GTA's Turbo upgrade (mod 18) the game swaps to the `Upgraded*` fields: the compact cars' whine
  (`hash_F4BC47C5`) and flutter dump valve (`hash_6E002307`) at +7 dB, as on the Futo and Blista2. The Rumpo
  template left them empty, so the upgrade used to silence the turbo.
