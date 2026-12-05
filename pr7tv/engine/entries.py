"""Build entries: one library item as one playlist line.

An entry is the text Paragon TV kept for each item while building a channel,
"<info>\\n<file>", where info is "<seconds>,<a>//<b>//<c>":

    TV episode   <show>//<label>[ (S01E02)]//<plot>
    anything else (movie, song)   <label>////<plot>

The first part (the show, for an episode) is what smart distribution and the
episode history group by. Ported from ChannelList.buildFileList.

Paragon TV read these fields out of Kodi's JSON text with patterns, so a
title holding a double quote was cut short there ('Say "Hi"' became 'Say \\');
here the text is used as it is. Line breaks in a plot become spaces, as they
did, and info is cut to 2036 characters.

Songs: Paragon TV had a music form, "<artist>//<track>. <title>//<album>",
but Kodi 17 lists a song's artist as an array, which its pattern never
matched, so songs were always written like movies ("249,Tourniquet////" in a
real channel 95). PR7-TV writes what Paragon TV actually wrote.
"""

from dataclasses import dataclass

MAX_INFO = 2036


def _flat(text):
    return text.replace("\r", " ").replace("\n", " ")


def _two(n):
    return ("0" if n < 10 else "") + str(n)


def item_seconds(item, probe=None):
    """How long an item lasts: stream details, else NFO runtime, else probe(file)."""
    seconds = item.duration or item.runtime
    if not seconds and probe is not None:
        try:
            seconds = int(probe(item.file) or 0)
        except Exception:
            seconds = 0
    return seconds


def info_text(item, seconds, show_season_episode=False):
    if item.showtitle:
        title = item.label
        if show_season_episode and item.season >= 0 and item.episode >= 0:
            title += " (S" + _two(item.season) + "E" + _two(item.episode) + ")"
        text = item.showtitle + "//" + title + "//" + item.plot
    else:
        text = item.label + "////" + item.plot
    return (str(seconds) + "," + _flat(text))[:MAX_INFO]


@dataclass(frozen=True)
class Entry:
    info: str
    file: str
    season: int = -1
    episode: int = -1

    @property
    def text(self):
        return self.info + "\n" + self.file

    @property
    def group(self):
        """What distribution groups by: the show (for anything else, its label)."""
        return group_of(self.text)


def group_of(entry_text):
    """The first part of an entry's info, read the way Paragon TV read it."""
    info = entry_text.split("\n")[0].split(",", 1)
    if len(info) < 2:
        return None
    return info[1].split("//")[0]


def path_of(entry_text):
    """The file of an entry ("info\\nfile"), as the episode history stores it."""
    parts = entry_text.split("\n")
    if len(parts) >= 2:
        return parts[1].strip()
    return entry_text


def make_entry(item, show_season_episode=False, probe=None):
    """The entry for an item, or None when it has no length (Paragon TV skipped those)."""
    seconds = item_seconds(item, probe)
    if seconds <= 0:
        return None
    season = episode = -1
    if item.showtitle:
        season, episode = item.season, item.episode
    return Entry(info_text(item, seconds, show_season_episode), item.file, season, episode)
