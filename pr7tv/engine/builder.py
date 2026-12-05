"""Building a channel: what goes in its playlist, written as channel_N.m3u.

Ported from Paragon TV's ChannelList.makeChannelList / buildFileList for the
genre channels (TV, movie and music genre: types 3, 4 and 12). The steps are
Paragon TV's, in its order:

1. The genre's items as Kodi's smart playlist gave them: random order, at most
   MediaLimit of them (channels 70-99, the music channels, have no limit).
2. Each item that has a length becomes an entry (entries.py).
3. TV genre channels with smart distribution on (the default): pick and order
   with distribution.py, keeping the episode history.
4. Other channels: shuffled.
5. At most 16384 entries, written to <data>/cache/channel_N.m3u.

Still to come: smart-playlist channels (type 0), the channel rules
(interleave / bumpers, play in order, don't include a show, ...) and
appending to a channel.
"""

import datetime
import json
import logging
import os
import random as _random

from . import distribution
from .channel import MODE_ORDERAIRDATE
from .config import TYPE_MOVIE_GENRE, TYPE_MUSIC_GENRE, TYPE_TV_GENRE
from .entries import make_entry
from .history import EpisodeHistory
from .library import EPISODES, MOVIES, SONGS
from .playlist import MAX_ITEMS, m3u_text

log = logging.getLogger("pr7tv.builder")

KIND_OF_TYPE = {TYPE_TV_GENRE: EPISODES, TYPE_MOVIE_GENRE: MOVIES, TYPE_MUSIC_GENRE: SONGS}

# The music channels rotate short clips all day, so MediaLimit doesn't cap them.
UNCAPPED_CHANNELS = range(70, 100)


class NotBuiltYet(Exception):
    """A channel of a kind PR7-TV can't build yet."""


class ChannelBuilder:
    def __init__(self, config, library, data_dir, rng=_random, probe=None):
        self.config = config
        self.library = library
        self.data_dir = data_dir
        self.cache_dir = os.path.join(data_dir, "cache")
        self.rng = rng
        self.probe = probe

    def m3u_path(self, number):
        return os.path.join(self.cache_dir, "channel_%d.m3u" % number)

    def entries(self, number, mode=0):
        """The entry texts channel `number` gets, in playlist order."""
        kind_type = self.config.channel_type(number)
        if kind_type not in KIND_OF_TYPE:
            raise NotBuiltYet("channel %d is type %d" % (number, kind_type))
        genre = self.config.channel_settings(number)[0]
        if not genre:
            return []

        limit = 0 if number in UNCAPPED_CHANNELS else self.config.media_limit()
        items = self.library.select(KIND_OF_TYPE[kind_type], genre, limit)

        show_se = self.config.get("ShowSeEp") == "true"
        made = [make_entry(item, show_se, self.probe) for item in items]
        made = [entry for entry in made if entry is not None]

        if mode & MODE_ORDERAIRDATE:
            made.sort(key=lambda entry: (entry.season, entry.episode))

        texts = [entry.text for entry in made]

        if kind_type == TYPE_TV_GENRE:
            if self.config.get("Channel_%d_smartdist" % number) != "false" and texts:
                texts = self._distribute(number, texts)
        else:
            self.rng.shuffle(texts)

        return texts[:MAX_ITEMS]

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
        texts = self.entries(number, mode)
        os.makedirs(self.cache_dir, exist_ok=True)
        path = self.m3u_path(number)
        with open(path + ".new", "w", encoding="utf-8") as handle:
            handle.write(m3u_text(texts))
        os.replace(path + ".new", path)
        log.info("channel %d: %d entries", number, len(texts))
        return texts
