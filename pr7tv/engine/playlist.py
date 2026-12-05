"""A channel's playlist: the channel_N.m3u files Paragon TV writes.

The format is Paragon TV's own, kept exactly so PR7-TV reads the channels a
Paragon TV box already has (and a satellite reads what a master pushes):

    #EXTM3U
    #EXTINF:<seconds>,<title>//<episode title>//<description>
    <file path>

Ported from Paragon TV's Playlist.py. The reading rules are the same, line for
line: the header can come after other lines, a duration may be written as a
float ("1336.865"), a title without "//" has no episode title, a line that
isn't #EXTINF is skipped, and at most 16385 items are read.
"""

import threading
from dataclasses import dataclass

MAX_ITEMS = 16384


@dataclass(frozen=True)
class PlaylistItem:
    duration: int = 0
    filename: str = ""
    description: str = ""
    title: str = ""
    episodetitle: str = ""

    @property
    def shown_episode_title(self):
        """The episode title as the guide shows it: "1x01. Pilot" -> "Pilot"."""
        epit = self.episodetitle
        if ". " in epit:
            epit = epit.split(". ", 1)[1]
        return epit


def parse_m3u(text):
    """The items in an m3u's text; None when it has no #EXTM3U header."""
    # Split exactly as Paragon TV's file reader did: on "\n" only, so a file
    # ending in a newline has one more, empty, line (which a last #EXTINF
    # takes as its file).
    lines = text.split("\n")
    realindex = -1

    for i, line in enumerate(lines):
        if line.startswith("#EXTM3U"):
            realindex = i
            break

    if realindex == -1:
        return None

    items = []
    for _ in range(len(lines)):
        if realindex + 1 >= len(lines):
            break
        if len(items) > MAX_ITEMS:
            break

        line = lines[realindex].rstrip()

        if line[:8] == "#EXTINF:":
            duration = 0
            title = episodetitle = description = ""
            index = line.find(",")

            if index > 0:
                duration = int(float(line[8:index]))
                title = line[index + 1:]
                index = title.find("//")

                if index >= 0:
                    episodetitle = title[index + 2:]
                    title = title[:index]
                    index = episodetitle.find("//")

                    if index >= 0:
                        description = episodetitle[index + 2:]
                        episodetitle = episodetitle[:index]

            realindex += 1
            items.append(PlaylistItem(duration, lines[realindex].rstrip(),
                                      description, title, episodetitle))

        realindex += 1

    return items


def m3u_text(entries):
    """An m3u's text from build entries ("<info>\\n<file>", see entries.py)."""
    return "#EXTM3U\n" + "".join("#EXTINF:" + entry + "\n" for entry in entries)


class Playlist:
    """The loaded items of one channel. Safe to read while another thread loads."""

    def __init__(self, items=()):
        self._lock = threading.Lock()
        self._items = list(items)
        self.totalDuration = sum(item.duration for item in self._items)

    def load(self, path):
        """Read an m3u. False if it can't be read, has no header or no items."""
        try:
            with open(path, "r", encoding="utf-8", errors="replace", newline="") as handle:
                text = handle.read()
        except OSError:
            items = None
        else:
            items = parse_m3u(text)

        with self._lock:
            self._items = items or []
            self.totalDuration = sum(item.duration for item in self._items)

        return bool(items)

    def size(self):
        with self._lock:
            return len(self._items)

    def item(self, index):
        """The item at index, wrapped into range; None when empty."""
        with self._lock:
            if not self._items:
                return None
            return self._items[index % len(self._items)]

    def items(self):
        """A copy of every item, taken in one go."""
        with self._lock:
            return list(self._items)
