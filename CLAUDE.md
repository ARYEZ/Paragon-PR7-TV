# Paragon PR7-TV: notes for Claude

**Paragon PR7-TV** is Paragon TV (the owner's Kodi 17.6 add-on, `ARYEZ/script.paragontv`, PseudoTV-style
channels) rebuilt outside Kodi as a Paragon PR7 family app. The owner's goal: **it works exactly the same as
Paragon TV**, without Kodi. The owner writes Python; explain the why of changes.

## Decisions (the owner's)

- **Python + PySide6**, like every family app (PR7-OS ships one venv at /opt/paragon/venv; Debian 13's Python
  3.13). Not Rust.
- **Two ways to install, one code base**: standalone (a minimal Debian 13 image that boots straight into PR7-TV
  full screen, LibreELEC-style; built in this repository, borrowing PR7-OS's live-build and look tools) and as a
  PR7-OS app (menu entry, optional "TV" session at the login screen). So: **nothing may depend on KDE Plasma**;
  only Python, Qt and the video engine. Settings, channels and history live in the same places either way.
- Runs on the owner's boxes (Alpha ... Epsilon, today on LibreELEC + Kodi 17.6, VAAPI video, media over NFS
  from 10.0.0.39). Master / satellite roles carry over.

## How it's built

- `pr7tv/engine/` (no Qt): the channel engine, ported from Paragon TV's ChannelList / Channel / Playlist /
  EpisodeHistory.
  - `playlist.py`: channel_N.m3u, parsed exactly as Paragon TV's Playlist.load (split on "\n" only, header
    anywhere, float durations, at most 16385 items).
  - `channel.py`: start modes (Resume / Real Time / Random) and the walk to the saved offset.
  - `library.py`: `LibraryItem` (the fields Paragon TV asked Kodi for) and `Library.select` (a genre's items in
    random order, at most N: what Kodi's smart playlist did). Filling it from NFO files is next.
  - `entries.py`: an item as an entry "<seconds>,<a>//<b>//<c>\n<file>"; the first part is the group (show).
  - `distribution.py`: smart distribution, spacing, statistics, Show Cap Editor caps.
  - `history.py`: episode history, same JSON files as Paragon TV.
  - `config.py`: Paragon TV's settings2.xml / settings.xml as Paragon TV reads them (ADDON_ONLY: the ones it
    read from settings.xml alone).
  - `builder.py`: genre channels (types 3, 4, 12) end to end, writes <data>/cache/channel_N.m3u.
- Not yet: NFO library, rules (Rules.py: interleave/bumpers, play in order, no show, (un)watched, plot filter,
  limit duration, rename, don't play), type 0 (user smart playlists), append, the scheduler (replaces the
  preset / startup / shutdown timers: no more killing the player), satellites, web remote, the screens (Qt
  Quick: overlay, EPG, sidebar, speed dial, episode browser; look from the Paragon skin `ARYEZ/skin.paragon`),
  video engine (Qt Multimedia vs libmpv: decided by a test on the boxes), CEC input, the images.

## Same as Paragon TV: the parity tests

- `tests/reference/paragontv`: an unchanged copy of Paragon TV's builder at a known commit (see its README) and
  the Kodi stand-ins from its own tests. `tests/reference_ptv.py` runs it under Python 3, answers its JSON-RPC
  from LibraryItems as Kodi 17 writes replies (alphabetical fields, compact: it reads them with regexes), fixes
  the stand-ins where they differ from Kodi (File.read is text), stops its file-lock timer.
- `kodi_choice` stands in for Kodi's database-side "random order, limit N" on both sides.
- `tests/test_parity.py`: generated libraries + settings, same seed, 3 builds each: m3u, history and stats must
  be identical. `tests/test_playlist.py`: m3u reading against Playlist.load on generated files.
- **Port new parts the same way**: copy the Paragon TV code into the reference if it isn't there, write the
  PR7-TV version, compare on generated input, and check the test fails when the port is broken on purpose.
- Known, intended differences (documented in entries.py): titles with " or \ (Paragon TV's regex reading cut
  them); plots with { } broke its reading. Things that can't change a channel: the "favour small shows" weights
  (every eligible episode is taken up to its cap, so they never decide anything; also true in Paragon TV).
- Unverified until the owner sends real files: Kodi's label format for episodes (the "1x01. " that the guide
  strips), what music channels' entries look like (Kodi lists artist as an array, which Paragon TV's pattern
  doesn't match), genre case matching (assumed case-insensitive: the library was on MySQL).

## Rules

- Behaviour questions: do what Paragon TV does. Fixing a Paragon TV bug is a decision for the owner: say so.
- Tests: `python -m pytest`. Never the real settings or system.
- Releases: bump `__version__` in `pr7tv/__init__.py`, add a `## x.y.z` to CHANGELOG.md. 0.0.x is pre-release.
