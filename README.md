# Paragon PR7-TV

**Paragon TV, reborn outside Kodi** as part of the Paragon PR7 family: channels built from your own library
that play around the clock like broadcast television, with the guide, the info bar, the sidebar and the
speed dial, working exactly the way Paragon TV does. Python and PySide6, like the rest of the family.

It installs two ways, from the same code with the same settings and channels:

- **On its own**, like LibreELEC: a small Debian 13 image that boots straight into PR7-TV full screen. Nothing
  else to manage, the TV remote over HDMI-CEC, family updates.
- **As part of PR7-OS**: an app in the menu, and optionally a "TV" choice at the login screen that opens
  straight into it.

A box moves between the two without rebuilding anything, and master / satellite boxes work the same either way.

**Status: 0.0.8: the engine, the station, the TV overlay and the guide.** No video yet.

| Done | |
|---|---|
| Channel playlists | Paragon TV's channel_N.m3u files, read and written the same way |
| TV, movie and music genre channels | Built as Paragon TV builds them: MediaLimit, smart distribution (show caps, the Show Cap Editor's caps, spacing), episode history, statistics |
| Where a channel starts | Resume, Real Time and Random, walked to the saved time |
| Settings | A box's own Paragon TV settings (settings2.xml, settings.xml) |
| Library | Read from the NFO files beside the media, files recorded under Paragon TV's addresses |
| Songs | Read from their tags, written as Paragon TV wrote them |
| Rules | Bumpers between episodes (interleave), the holiday plot filter, hidden channels, global rules |
| Smart-playlist channels | The holiday channels' plot searches |
| Scheduler | The presets (Alpha to Zeta) and their ten phases, at Paragon TV's times |
| Start-up | Channels loaded or rebuilt and placed in time, as Paragon TV's start-up |
| Television | Live channels, up / down, typed numbers, speed dial, next item, dead items, times saved |
| Station | All of it together, carrying out the day plan's steps |
| TV overlay | Channel number, info bar, channel bug, coming up next, paused, the music screen |
| Guide (EPG) | Five channels by an hour and a half, moving about, the selected show's info and art, Select to tune or "Tune in at ..." |

Next: the video engine (from the video test on a box, below), the sidebar (which opens the guide; G does for
now) and speed dial, then satellites.

Run it: `python -m pr7tv --data FOLDER` (a Paragon TV data folder with a `pr7tv.json`; see
`pr7tv/engine/station.py`). Screens as pictures: `QT_QPA_PLATFORM=offscreen python tools/screenshots.py OUT`.

## The video test

On one box booted from a PR7-OS (or Debian 13) live USB stick, in a terminal on the live desktop:

```
curl -fsSL https://raw.githubusercontent.com/ARYEZ/Paragon-PR7-TV/main/tools/video_test.sh | bash
```

About ten minutes; it changes nothing on the box's own disk, and writes `~/pr7tv-video-test.txt`, which
decides between Qt Multimedia and mpv. Add `-s -- --soak 30` after `bash` for a 30-minute run of random
channel changes per engine.

## Same as Paragon TV, checked

`tests/test_parity.py` runs Paragon TV's own builder (a frozen copy in `tests/reference`) next to PR7-TV's on
generated libraries and settings, from the same random state, and checks they write the same channels, the
same episode history and the same statistics, build after build.

## Develop

```
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

Based on Paragon TV, which is based on PseudoTV by Jason102. GNU GPL v3 (`LICENSE`).
