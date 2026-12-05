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

**Status: 0.0.4, the channel engine.** No screen yet.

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

Next: the video test on the boxes, then the app around the engine (playing channels, carrying out the
scheduler's steps, satellites) and the screens.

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
