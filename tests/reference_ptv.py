"""Paragon TV's own channel builder, run here next to PR7-TV's.

The add-on's code (tests/reference/paragontv, frozen at a known commit) runs
under the Kodi stand-ins its own tests use. In place of Kodi's library this
answers its JSON-RPC from a list of LibraryItems, writing the reply the way
Kodi 17 does (fields in alphabetical order, compact), because the add-on reads
those replies with patterns rather than a JSON parser.

Kodi's smart playlists choose "random order, at most N" in the database,
which no seed reproduces; `kodi_choice` stands in for that on both sides, so
the comparison starts from the same candidates and covers everything after.
"""

import hashlib
import importlib
import json
import os
import random
import re
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCE = os.path.join(HERE, "reference", "paragontv")
LIB = os.path.join(REFERENCE, "resources", "lib")
STUBS = os.path.join(REFERENCE, "tests", "kodistubs")

_KIND_TYPES = {"episodes": "episode", "movies": "movie", "songs": "song"}


def kodi_choice(items, kind, genre, limit, salt):
    """The same "random order, at most limit" for both builders, from a salt."""
    wanted = genre.strip().lower()
    chosen = [item for item in items
              if item.kind == kind and any(g.strip().lower() == wanted for g in item.genres)]
    chosen.sort(key=lambda item: hashlib.sha1((salt + "\0" + item.file).encode("utf-8")).hexdigest())
    return chosen[:limit] if limit > 0 else chosen


def kodi_file(item):
    """One item as Kodi 17's Files.GetDirectory lists it."""
    return {
        "album": item.album,
        "artist": [item.artist] if item.artist else [],
        "duration": item.duration,
        "episode": item.episode,
        "file": item.file,
        "filetype": "file",
        "genre": list(item.genres),
        "label": item.label,
        "playcount": item.playcount,
        "plot": item.plot,
        "runtime": item.runtime,
        "season": item.season,
        "showtitle": item.showtitle,
        "track": item.track,
        "type": _KIND_TYPES[item.kind],
    }


def kodi_json(result):
    return json.dumps({"id": 1, "jsonrpc": "2.0", "result": result},
                      ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def write_settings(path, values):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("<settings>\n")
        for key, value in values.items():
            handle.write('    <setting id="%s" value="%s" />\n' % (key, value.replace('"', "&quot;")))
        handle.write("</settings>\n")


class Overlay:
    isMaster = True
    isExiting = False
    timeStarted = 0


class ReferencePTV:
    """The add-on's ChannelList with its data in `profile`."""

    def __init__(self, profile):
        self.profile = profile
        for path in (STUBS, LIB):
            if path not in sys.path:
                sys.path.insert(0, path)
        if not hasattr(threading, "activeCount"):
            threading.activeCount = threading.active_count

        import xbmcaddon
        xbmcaddon._INFO["profile"] = profile
        self.xbmcaddon = xbmcaddon
        import xbmc
        self.xbmc = xbmc
        xbmc.executeJSONRPC = self._rpc
        import xbmcvfs

        class File(xbmcvfs.File):
            """Kodi's File: read() is text, readBytes() bytes (the stub's read() was bytes)."""

            def read(self, count=None):
                data = self._handle.read() if count is None else self._handle.read(count)
                return data.decode("utf-8", "replace")

            def readBytes(self, count=None):
                return bytearray(self._handle.read() if count is None else self._handle.read(count))

        xbmcvfs.File = File

        for name in ("Globals", "Settings", "FileAccess", "Playlist", "Channel", "Rules",
                     "EpisodeHistory", "VideoParser", "GlobalRulesHandler", "ChannelList"):
            sys.modules.pop(name, None)
        self.Globals = importlib.import_module("Globals")
        # Globals starts a file-lock refresher that re-arms itself every 4 s
        # for as long as the add-on runs; here nothing would ever stop it.
        lock = self.Globals.GlobalFileLock
        lock.isExiting = True
        lock.refreshLocksTimer.cancel()
        self.ChannelListModule = importlib.import_module("ChannelList")
        self.Channel = importlib.import_module("Channel").Channel
        # Python 2's unicode(bytes, encoding, errors), which sendJSON uses.
        self.ChannelListModule.unicode = lambda data, encoding="utf-8", errors="strict": (
            data.decode(encoding, errors) if isinstance(data, bytes) else data)

        self.items = []
        self.salt = ""

    def _rpc(self, request):
        if isinstance(request, bytes):
            request = request.decode("utf-8")
        payload = json.loads(request)
        method = payload.get("method")
        if method == "Files.GetDirectory":
            return kodi_json({"files": [kodi_file(i) for i in self._smart_playlist(payload["params"]["directory"])],
                              "limits": {"end": 0, "start": 0, "total": 0}})
        if method in ("VideoLibrary.GetTVShows", "VideoLibrary.GetMovies", "AudioLibrary.GetAlbums"):
            return kodi_json({"limits": {"end": 0, "start": 0, "total": 0}})
        raise AssertionError("unexpected JSON-RPC: " + request)

    def _smart_playlist(self, path):
        """The items of a genre .xsp the add-on wrote, chosen as kodi_choice chooses."""
        with open(path, "r", encoding="utf-8") as handle:
            xsp = handle.read()
        kind = re.search(r'<smartplaylist type="(.*?)">', xsp).group(1)
        genre = re.search(r"<value>(.*?)</value>", xsp).group(1)
        genre = genre.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
        limit = re.search(r"<limit>(\d+)</limit>", xsp)
        return kodi_choice(self.items, kind, genre, int(limit.group(1)) if limit else 0, self.salt)

    def build(self, number, settings2, settings, items, salt, seed):
        """Build channel `number` the add-on's way. The m3u's text."""
        cache = os.path.join(self.profile, "cache")
        for folder in ("", "generated", "stored", "history"):
            os.makedirs(os.path.join(cache, folder), exist_ok=True)
        write_settings(os.path.join(self.profile, "settings2.xml"), settings2)
        self.xbmcaddon.SETTINGS.clear()
        self.xbmcaddon.SETTINGS.update(settings)
        self.Globals.ADDON_SETTINGS.loadSettings()
        self.items = items
        self.salt = salt

        cl = self.ChannelListModule.ChannelList()
        cl.myOverlay = Overlay()
        cl.background = True
        cl.mediaLimit = self.Globals.MEDIA_LIMIT[int(self.Globals.ADDON.getSetting("MediaLimit"))]
        cl.showSeasonEpisode = self.Globals.ADDON.getSetting("ShowSeEp") == "true"
        cl.channels = [self.Channel() for _ in range(number)]
        cl.settingChannel = number

        kind = int(settings2["Channel_%d_type" % number])
        random.seed(seed)
        assert cl.makeChannelList(number, kind, settings2.get("Channel_%d_1" % number, ""), "")
        with open(os.path.join(cache, "channel_%d.m3u" % number), "r", encoding="utf-8") as handle:
            return handle.read()
