"""Building a channel: what goes in its playlist, written as channel_N.m3u.

Ported from Paragon TV's ChannelList (makeChannelList, buildFileList and the
rule calls around them). The steps are Paragon TV's, in its order:

1. The channel's items:
   - genre channels (TV 3, movie 4, music 12): the genre's items as Kodi's
     smart playlist gave them, random order, at most MediaLimit (channels
     70-99, the music channels, have no limit);
   - smart-playlist channels (0): what the .xsp selects (xsp.py).
2. The channel's item rules (plot filter) drop items; each item that has a
   length becomes an entry (entries.py).
3. TV genre channels with smart distribution on (the default): pick and order
   with distribution.py, keeping the episode history. Others: shuffled when
   their playlist's order is random (genre channels always are).
4. At most 16384 entries, then the list rules (interleave: the bumpers).
5. Written to <data>/cache/channel_N.m3u. A channel with Don't Play This
   Channel is built but hidden.

Channels are built in the order asked (Paragon TV went 1, 2, 3 ...), and an
interleave draws from its source channel as built in this run, else as saved.
"""

import datetime
import json
import logging
import os
import random as _random

from . import distribution
from .channel import MODE_ORDERAIRDATE
from .config import TYPE_MOVIE_GENRE, TYPE_MUSIC_GENRE, TYPE_PLAYLIST, TYPE_TV_GENRE
from .entries import make_entry
from .history import EpisodeHistory
from .library import EPISODES, MOVIES, SONGS
from .playlist import MAX_ITEMS, Playlist, m3u_text, parse_m3u
from .rules import FINAL, ITEM, LIST, DontAddChannel, Interleave, PlotFilter, rules_for
from .xsp import read_xsp

log = logging.getLogger("pr7tv.builder")

KIND_OF_TYPE = {TYPE_TV_GENRE: EPISODES, TYPE_MOVIE_GENRE: MOVIES, TYPE_MUSIC_GENRE: SONGS}

# The music channels rotate short clips all day, so MediaLimit doesn't cap them.
UNCAPPED_CHANNELS = range(70, 100)

SPECIAL_PROFILE = "special://profile/"


def kodi_userdata(data_dir):
    """What special://profile/ means for Paragon TV's data folder: Kodi's userdata, two folders up from
    userdata/addon_data/script.paragontv (the boxes: /storage/.kodi/userdata, where a type 0 channel's
    playlists/video/<name>.xsp is). A folder laid out otherwise (a try-out) is its own."""
    parent = os.path.dirname(os.path.normpath(data_dir))
    if os.path.basename(parent) == "addon_data":
        return os.path.dirname(parent)
    return data_dir


class NotBuiltYet(Exception):
    """A channel of a kind PR7-TV can't build yet."""


class ChannelBuilder:
    def __init__(self, config, library, data_dir, rng=_random, probe=None, kodi_profile=None):
        """kodi_profile: the folder special://profile/ means (Kodi's userdata), for type 0 playlists."""
        self.config = config
        self.library = library
        self.data_dir = data_dir
        self.cache_dir = os.path.join(data_dir, "cache")
        self.kodi_profile = kodi_profile or data_dir
        self.rng = rng
        self.probe = probe
        self.built = {}
        self.hidden = set()

    def m3u_path(self, number):
        return os.path.join(self.cache_dir, "channel_%d.m3u" % number)

    def resolve(self, path):
        if path.startswith(SPECIAL_PROFILE):
            return os.path.join(self.kodi_profile, path[len(SPECIAL_PROFILE):])
        return path

    def channel_count(self):
        return self.config.channel_count(self.resolve)

    def _items(self, number, kind_type):
        """(items, shuffle afterwards?) for the channel's type."""
        setting1 = self.config.channel_settings(number)[0]
        if kind_type == TYPE_PLAYLIST:
            playlist = read_xsp(self.resolve(setting1))
            return self.library.smart(playlist, self.rng), playlist.random
        if kind_type in KIND_OF_TYPE:
            if not setting1:
                return [], True
            limit = 0 if number in UNCAPPED_CHANNELS else self.config.media_limit()
            return self.library.select(KIND_OF_TYPE[kind_type], setting1, limit), True
        raise NotBuiltYet("channel %d is type %d" % (number, kind_type))

    def entries(self, number, mode=0):
        """The entry texts channel `number` gets, in playlist order."""
        kind_type = self.config.channel_type(number)
        rules = rules_for(self.config, number, kind_type)
        items, shuffled = self._items(number, kind_type)

        filters = [(rule, rule.patterns()) for rule in rules if isinstance(rule, PlotFilter)]
        items = [item for item in items if all(rule.keeps(item, p) for rule, p in filters)]

        show_se = self.config.get("ShowSeEp") == "true"
        made = [make_entry(item, show_se, self.probe) for item in items]
        made = [entry for entry in made if entry is not None]

        if mode & MODE_ORDERAIRDATE:
            made.sort(key=lambda entry: (entry.season, entry.episode))

        texts = [entry.text for entry in made]

        if kind_type == TYPE_TV_GENRE:
            if self.config.get("Channel_%d_smartdist" % number) != "false" and texts:
                texts = self._distribute(number, texts)
        elif shuffled:
            self.rng.shuffle(texts)

        texts = texts[:MAX_ITEMS]
        for rule in rules:
            if isinstance(rule, Interleave):
                texts = rule.apply(texts, self._source_items, self.channel_count(), self.rng)
        return texts[:MAX_ITEMS], rules

    def _source_items(self, number):
        """Another channel's items: as built in this run, else its saved m3u."""
        if number in self.built:
            return parse_m3u(m3u_text(self.built[number])) or []
        playlist = Playlist()
        playlist.load(self.m3u_path(number))
        return playlist.items()

    def _distribute(self, number, texts):
        limit = min(len(texts), MAX_ITEMS)
        history = None
        if self.config.flag("EpisodeHistory_Enabled"):
            history = EpisodeHistory(number, os.path.join(self.cache_dir, "history"))
            history.load()

        caps = distribution.parse_show_caps(self.config.get("ShowCapOverrides"))
        texts = distribution.distribute(texts, limit, caps, history,
                                        self.config.flag("WatchBasedHistory"), self.rng)

        if self.config.flag("DistributionStats_Enabled"):
            self._save_stats(number, distribution.stats(texts, limit, caps))
        return texts

    def _save_stats(self, number, stats):
        folder = os.path.join(self.cache_dir, "distribution_stats")
        stats["timestamp"] = datetime.datetime.now().isoformat()
        try:
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, "channel_%d_stats.json" % number), "w") as handle:
                json.dump(stats, handle, indent=2)
        except OSError as error:
            log.error("channel %d: can't save its statistics (%s)", number, error)

    def build(self, number, mode=0):
        """Build channel `number` and write its m3u. The entry texts it got."""
        texts, rules = self.entries(number, mode)
        os.makedirs(self.cache_dir, exist_ok=True)
        path = self.m3u_path(number)
        with open(path + ".new", "w", encoding="utf-8") as handle:
            handle.write(m3u_text(texts))
        os.replace(path + ".new", path)

        self.built[number] = texts
        if any(isinstance(rule, DontAddChannel) for rule in rules if FINAL in rule.stages):
            self.hidden.add(number)
        else:
            self.hidden.discard(number)
        log.info("channel %d: %d entries%s", number, len(texts),
                 " (hidden)" if number in self.hidden else "")
        return texts


__all__ = ["ChannelBuilder", "NotBuiltYet", "ITEM", "LIST", "FINAL"]
