"""What the TV overlay shows, and when. No Qt here (the QML only draws it).

Ported from Paragon TV's Overlay (showChannelLabel / hideChannelLabel,
showInfo / hideInfo / setShowInfo, updateChannelBug, notificationAction /
showComingUpOverlay, the pause overlay) and its window,
script.paragontv.TVOverlay.xml:

- the channel number, big at the top right, for 5 s after a change or while a
  number is typed;
- the info bar (Now Playing / Coming Up / Already Seen, the show, the episode,
  the plot and the channel's logo) for 5 s after a typed change (or every
  change with InfoOnChange), 10 s on Select or Info, moved through with
  right (later items) while it's up;
- the channel bug: the channel's logo, faint, at the bottom right (ShowChannelBug);
- "Coming up next" with the next item's title and art, for 8 s, once per item,
  when an item has between 90 and 8 s left (EnableComingUp);
- the pause screen when the player's paused;
- the music screen for audio items: artist fanart, time left, title, artist.

The UI calls `view(now)` a few times a second and draws what it returns.
"""

import os

from ..engine.music import AUDIO_EXTS

LABEL_SECONDS = 5.0
INFO_SECONDS_CHANGE = 5.0
INFO_SECONDS_ASKED = 10.0
COMING_UP_CHECK = 5.0
COMING_UP_BEFORE_END = 90
COMING_UP_SHOWN = 8
ART_FILES = ("landscape.jpg", "landscape.png", "fanart.jpg", "fanart.png", "banner.jpg", "banner.png")
VIDEO_EXTS = (".mkv", ".mp4", ".avi", ".mpg", ".mpeg", ".mov")

NOW_PLAYING, COMING_UP, ALREADY_SEEN = "Now Playing", "Coming Up", "Already Seen"


def ascii_name(text):
    """Paragon TV's ascii(): the logo file names drop anything outside ASCII."""
    return text.encode("ascii", "ignore").decode("ascii")


def is_audio(path):
    return os.path.splitext(path)[1].lower() in AUDIO_EXTS


def time_left_text(seconds):
    """Kodi's MusicPlayer.TimeRemaining(m:ss)."""
    seconds = max(0, int(seconds))
    return "%d:%02d" % (seconds // 60, seconds % 60)


class ScreenState:
    def __init__(self, tv, config, logos_dir, icon, local_path=lambda path: None, artist_of=lambda path: "",
                 bugs_dir=None):
        """local_path(recorded file) -> the file on this machine (or None); artist_of(file) -> the song's artist;
        bugs_dir: Paragon TV's cache/ChannelBug (CHANNELBUG_LOC)."""
        self.tv = tv
        self.config = config
        self.logos_dir = logos_dir
        self.bugs_dir = bugs_dir
        self.icon = icon
        self.local_path = local_path
        self.artist_of = artist_of
        self.info_on_change = config.get("InfoOnChange") == "true"
        self.show_bug = config.get("ShowChannelBug") == "true"
        self.coming_up_on = config.get("EnableComingUp") == "true"
        self.label_until = 0.0
        self.label_text = ""
        self.info_until = 0.0
        self.info_offset = 0
        self.coming_up_until = 0.0
        self.coming_up = None
        self.next_check = 0.0
        self.notified = (None, None)
        self.channel_seen = None

    # -- what happened ---------------------------------------------------------------------

    def channel_changed(self, now, typed=False):
        """A channel change (typed: entered as a number) shows the number, and the info as Paragon TV did."""
        self.label_text = str(self.tv.current)
        self.label_until = now + LABEL_SECONDS
        if typed or self.info_on_change:
            self.show_info(now, INFO_SECONDS_CHANGE)
        self.next_check = now + 10.0
        self.channel_seen = self.tv.current

    def digit_typed(self, now):
        if self.tv.input_channel > 0:
            self.label_text = str(self.tv.input_channel)
            self.label_until = now + LABEL_SECONDS
            self.show_info(now, INFO_SECONDS_CHANGE)

    def show_info(self, now, seconds=INFO_SECONDS_ASKED):
        self.info_offset = 0 if self.info_until <= now else self.info_offset
        self.info_until = now + seconds
        self.label_text = self.label_text if self.label_until > now else str(self.tv.current)
        self.label_until = max(self.label_until, self.info_until)

    def hide_info(self):
        self.info_until = 0.0
        self.info_offset = 0
        self.label_until = 0.0

    def info_key(self, now):
        if self.info_until > now:
            self.hide_info()
        else:
            self.show_info(now)

    def right(self, now):
        """Right while the info is up: the next item. True if it was used."""
        if self.info_until <= now:
            return False
        self.info_offset += 1
        self.show_info(now)
        return True

    # -- what to draw ------------------------------------------------------------------------

    def logo(self, name, suffix=""):
        path = os.path.join(self.logos_dir, ascii_name(name) + suffix + ".png")
        return path if os.path.exists(path) else ""

    def bug(self, name):
        """Overlay.updateChannelBug: only for a channel with a logo; Paragon TV's own bug picture for it
        (cache/ChannelBug/<name>.png: the logo it made 40 % opaque, or one put there by hand) when there is one,
        drawn at the skin's 25 % (control 103); else (Paragon TV would make one) the logo itself at 10 %, which
        looks the same. (path, opacity)."""
        if not self.show_bug or not self.logo(name):
            return "", 0.0
        if self.bugs_dir:
            made = os.path.join(self.bugs_dir, ascii_name(name) + ".png")
            if os.path.exists(made):
                return made, 0.25
        return self.logo(name), 0.1

    def playing_file(self, item):
        """What's on screen: the show playing in the channel's place (Special Programming), else the channel's."""
        tv = self.tv
        if getattr(tv, "preempting", False) and getattr(tv, "on_demand", None):
            return tv.on_demand
        return item.filename if item else ""

    def _item(self, offset=0):
        channel = self.tv.channels[self.tv.current - 1]
        return channel.playlist.item(self.tv.playing_index + offset)

    def _check_coming_up(self, now):
        if now < self.next_check:
            return
        self.next_check = now + COMING_UP_CHECK
        tv = self.tv
        if not self.coming_up_on or not tv.player.is_playing() or not tv.current:
            return
        key = (tv.current, tv.playing_index)
        if self.notified == key:
            return
        item = self._item()
        position = tv.player.position()
        if item is None or position is None:
            return
        left = item.duration - position
        if COMING_UP_SHOWN < left < COMING_UP_BEFORE_END:
            nxt = self._item(1)
            self.coming_up = {"title": nxt.title, "episode": nxt.shown_episode_title,
                              "image": self.coming_up_art(nxt.filename)}
            self.coming_up_until = now + COMING_UP_SHOWN
            self.notified = key

    def show_art(self, recorded):
        """A show's art: its folder's landscape / fanart / banner (a season folder's parent), or ""."""
        local = self.local_path(recorded) or (recorded if recorded and os.path.isfile(recorded) else None)
        if local and local.lower().endswith(VIDEO_EXTS):
            folder = os.path.dirname(local)
            root = os.path.dirname(folder) if "season" in folder.lower() else folder
            for name in ART_FILES:
                path = os.path.join(root, name)
                if os.path.exists(path):
                    return path
        return ""

    def coming_up_art(self, recorded):
        """The next show's art, else the channel's landscape logo, its logo, or the icon."""
        found = self.show_art(recorded)
        if found:
            return found
        name = self.tv.channels[self.tv.current - 1].name
        return self.logo(name, "_landscape") or self.logo(name) or self.icon

    def view(self, now):
        """Everything the overlay draws right now, as plain values."""
        tv = self.tv
        if not tv.current or tv.stopped:
            return {"on": False}
        if self.channel_seen != tv.current:
            self.channel_changed(now)
        self._check_coming_up(now)
        channel = tv.channels[tv.current - 1]
        item = self._item()
        info_item = self._item(self.info_offset)
        position = tv.player.position() or 0
        audio = bool(item and is_audio(item.filename))
        view = {
            "on": True,
            "channel": tv.current,
            "label": self.label_text if self.label_until > now else "",
            "info": self.info_until > now,
            "status": NOW_PLAYING if self.info_offset == 0 else COMING_UP if self.info_offset > 0 else ALREADY_SEEN,
            "title": info_item.title if info_item else "",
            "episode": info_item.shown_episode_title if info_item else "",
            "plot": info_item.description if info_item else "",
            "logo": self.logo(channel.name),
            "bug": self.bug(channel.name)[0],
            "bug_opacity": self.bug(channel.name)[1],
            "coming_up": self.coming_up if self.coming_up_until > now else None,
            "paused": tv.player.is_paused(),
            # the file actually playing (Overlay.updateNowPlayingArt: Player.getPlayingFile()): a show picked from the
            # speed dial or On Demand, not the channel's own show it stands in for (the owner, 2026-12-12)
            "art": self.show_art(self.playing_file(item)) if tv.player.is_paused() else "",
            "music": None,
        }
        if audio:
            view["music"] = {"title": item.title, "artist": self.artist_of(item.filename),
                             "time_left": time_left_text(item.duration - position),
                             "fanart": self.music_fanart(item.filename)}
        return view

    def music_fanart(self, recorded):
        """Overlay.updateNowPlayingArt's PTV.NowPlaying.MusicFanart: fanart.jpg / .png in the folder above the
        song's (the artist's), then in the song's own (the album's); "" for the default."""
        local = self.local_path(recorded)
        if local:
            folder = os.path.dirname(local)
            for candidate in (os.path.dirname(folder), folder):
                for name in ("fanart.jpg", "fanart.png"):
                    path = os.path.join(candidate, name)
                    if os.path.exists(path):
                        return path
        return ""
