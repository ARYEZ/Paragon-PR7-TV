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

**Status: 0.0.96: the television, its screens and the day plan; the first standalone image (being tested).**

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
| Station | All of it together, carrying out the day plan's steps: shutdowns and startups, maintenance (NFO renamers, library, rebuild) with Paragon TV's notifications; the master's push to its satellites, a satellite following the master's preset |
| TV overlay | Channel number, info bar, channel bug, coming up next, paused, the music screen |
| Channel 99 | The info channel's seven pages over the music: calendar (Sonarr / Radarr), recently added, spotlight, the server, the library, the box, the Paragon Professor (Kiwix), with the weather (Open-Meteo) |
| Video | mpv (chosen by the video test), drawn under the overlay and guide; channel changes, the next show, pause |
| Guide (EPG) | Five channels by an hour and a half, moving about, the selected show's info and art, Select to tune or "Tune in at ..." |
| Sidebar | Slides in with the menu keys (C, M, S, Menu) or Left while the info is up; EPG Guide, Speed Dial, Silence, Blackout, the time and time left |
| Speed dial | Three show and four channel slots with their pictures and frames; jump to a channel, assign, change or remove a slot, the slot menu (long press) |
| Kodi's select dialog | As the Paragon skin draws it, for the speed dial's menus and lists |
| Seasons and episodes | A speed dial show's seasons, then a season's episodes with year, thumbnail and plot |
| Special Programming | The chosen episode in place of the channel, back to the channel live when it ends or on X |
| Video Info | What's playing: its picture and resolution, audio and video badges |
| On Demand | Kodi's file browser over the video shares; the picked file plays as Special Programming |
| Playback | The playback settings panel: zoom, volume amplification, audio offset and stream, passthrough, subtitles, set as default |
| Favorites | Favorite shows: the pop-up 60 seconds before one starts, adding from the library, upcoming airings |
| Home screen | skin.paragon's home screen while the TV is off: the clock, the date and the menu under the PARAGON TV mark; Paragon TV starts the TV, Settings the box's settings (updates, restart, shut down, about) |
| Paragon Home | The owner's smart-home add-on, from its own code, on the master: its web remote (TV tab, lights, plugs, scenes, sequences) and playback lighting, with PR7-TV as the television |
| Standalone image | A USB stick that installs PR7-TV on a box, keeping the Paragon TV that was on it; the box starts straight into PR7-TV and updates itself (see below) |

Not yet: the sidebar's Paragon Home; typing a favorite's name; Satellite Alignment (installing by hand).

Run it: `python -m pr7tv --data FOLDER` (a Paragon TV data folder with a `pr7tv.json`; see
`pr7tv/engine/station.py`; `--windowed`, `--no-video`, `--no-schedule`). Screens as pictures:
`QT_QPA_PLATFORM=offscreen python tools/screenshots.py OUT`.

## The standalone box

The ISO is on the [releases](https://github.com/ARYEZ/Paragon-PR7-TV/releases) (the newest one that has an
ISO). Write it to a USB stick (balenaEtcher, Rufus in DD mode, or `dd`), start the box from it and pick
**Install PR7-TV on this box**, then the disk. Like LibreELEC's installer, it erases that disk, but first:

- **A box running LibreELEC with Paragon TV keeps its Paragon TV**: the installer reads it off the disk before
  erasing it and puts it back: the data folder (channels, settings, history), the logos, the skin's font and
  genre pictures, root's SSH keys (the master's push keeps working), the box's name, time zone, fixed network
  address and Kodi's sound output.
- A box with nothing on it asks, the first time it starts, for another box to copy Paragon TV from (its address
  and root password; LibreELEC's is "libreelec").

The box then starts straight into PR7-TV, full screen, with the "NOW LOADING" splash. It mounts the server's
shares the channels use, keeps Paragon TV's places (/storage/.kodi/...) so LibreELEC masters and satellites
and PR7-TV ones work together, and lets root in over SSH (password "pr7tv" on a fresh install; `passwd` changes
it). Once a day it checks for a new PR7-TV version and gets it ready; it switches over the next time the
television is off, and goes back to the version before if the new one won't start.

### On a Raspberry Pi 5 (or 4)

The Pi's card image is on the releases too (`PR7-TV-<version>-pi.img.xz`). Write it to a microSD card (16 GB or
more) with Raspberry Pi Imager ("Use custom"; balenaEtcher failed on it twice for the owner), put it in the Pi, plug in the TV (the HDMI port
next to the power socket), a network cable and the remote, and power it up. The first start fills the card and
gives the box its own SSH keys, then asks for another box to copy Paragon TV from, as a new PC box does. After
that it's the same box: the same updates, settings, satellites, web remote and Sentry.

## Try it on a computer

On a PR7-OS (or Debian 13) computer on the same network as the server, logged in as its admin account, in a
terminal (PR7TV_BOX: one of the boxes, by name or address; its channels and logos are copied over SSH the first
time, nothing on the box changes):

```
curl -fsSL https://raw.githubusercontent.com/ARYEZ/Paragon-PR7-TV/main/tools/try_pr7tv.sh | PR7TV_BOX=10.0.0.X bash
```

It installs what PR7-TV needs into `~/pr7tv`, mounts the server's shares read-only while it runs and starts
PR7-TV full screen with the box's channels, where they are now. The day plan is off for a try-out. Keys: up /
down, numbers, Enter, I, C / M / S (sidebar: guide, speed dial...), P (pause), Esc (off), Q (quit). Run it again without PR7TV_BOX to use the
same copy.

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
