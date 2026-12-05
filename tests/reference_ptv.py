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


def _hash_order(items, salt):
    return sorted(items, key=lambda item: hashlib.sha1((salt + "\0" + item.file).encode("utf-8")).hexdigest())


def kodi_smart(items, path, salt):
    """What Kodi gives for a user's smart playlist: its matches, in random order when it says so.

    Kodi's own selection can't run here; PR7-TV's reading of the playlist
    (xsp.py) stands in for it on both sides, so the comparison covers what
    comes after.
    """
    from pr7tv.engine.library import Library
    from pr7tv.engine.xsp import matches, read_xsp
    playlist = read_xsp(path)
    chosen = [item for item in Library(items).items if matches(playlist, item)]
    if playlist.random:
        chosen = _hash_order(chosen, salt)
    return chosen[:playlist.limit] if playlist.limit > 0 else chosen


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

        # The stub's translatePath turns special://profile/<anything> into the
        # profile folder itself, and its file functions can't see special://
        # at all; Kodi maps the path under the profile.
        def translate(path):
            if path.startswith("special://profile/"):
                return os.path.join(profile, path[len("special://profile/"):])
            return path

        xbmc.translatePath = translate
        xbmcvfs.translatePath = translate
        real = xbmcvfs._real
        xbmcvfs._real = lambda path: real(translate(path) if path else path)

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
        """The items of a .xsp: the add-on's genre ones as kodi_choice, a user's as kodi_smart."""
        with open(path, "r", encoding="utf-8") as handle:
            xsp = handle.read()
        if 'field="genre"' not in xsp:
            return kodi_smart(self.items, path, self.salt)
        kind = re.search(r'<smartplaylist type="(.*?)">', xsp).group(1)
        genre = re.search(r"<value>(.*?)</value>", xsp).group(1)
        genre = genre.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
        limit = re.search(r"<limit>(\d+)</limit>", xsp)
        return kodi_choice(self.items, kind, genre, int(limit.group(1)) if limit else 0, self.salt)

    def build(self, numbers, settings2, settings, items, salt, seed):
        """Build the channels, in order, the add-on's way: {number: (m3u text, shown?)}.

        As its setupChannel does for each: the channel's rules, then the
        global ones, then makeChannelList, then the channel's final rules.
        """
        cache = os.path.join(self.profile, "cache")
        for folder in ("", "generated", "stored", "history"):
            os.makedirs(os.path.join(cache, folder), exist_ok=True)
        write_settings(os.path.join(self.profile, "settings2.xml"), settings2)
        self.xbmcaddon.SETTINGS.clear()
        self.xbmcaddon.SETTINGS.update(settings)
        self.Globals.ADDON_SETTINGS.loadSettings()
        self.items = items
        self.salt = salt

        Globals = self.Globals
        cl = self.ChannelListModule.ChannelList()
        cl.myOverlay = Overlay()
        cl.background = True
        cl.forceReset = False
        cl.mediaLimit = Globals.MEDIA_LIMIT[int(Globals.ADDON.getSetting("MediaLimit"))]
        cl.showSeasonEpisode = Globals.ADDON.getSetting("ShowSeEp") == "true"
        cl.findMaxChannels()
        cl.channels = [self.Channel() for _ in range(max(max(numbers), cl.maxChannels))]
        handler = importlib.import_module("GlobalRulesHandler").GlobalRulesHandler()

        random.seed(seed)
        built = {}
        for number in numbers:
            channel = cl.channels[number - 1]
            kind = int(settings2["Channel_%d_type" % number])
            channel.loadRules(number)
            if handler.isChannelTypeEnabled(kind):
                handler.applyGlobalRules(channel, kind)
            cl.settingChannel = number
            assert cl.makeChannelList(number, kind, settings2.get("Channel_%d_1" % number, ""), "")
            path = os.path.join(cache, "channel_%d.m3u" % number)
            channel.setPlaylist(path)
            channel.isSetup = True
            channel.isValid = True
            cl.runActions(Globals.RULES_ACTION_FINAL_MADE, number, channel)
            with open(path, "r", encoding="utf-8") as handle:
                built[number] = (handle.read(), channel.isValid)
        return built


class FakeTime:
    """time.time() frozen at `now` for the add-on's ChannelList (sleep does nothing)."""

    def __init__(self, now):
        self.now = now

    def time(self):
        return self.now

    def sleep(self, seconds):
        pass


def setup_list(reference, settings2, settings, items, salt, seed, now, time_started, m3us):
    """Paragon TV's start-up (ChannelList.setupList) on these files. What it left behind:

    {"channels": [per channel: valid, position, offset, played, paused, mode, name, file],
     "settings2": settings2.xml afterwards, "settings": the add-on settings afterwards,
     "m3u": {number: text}}.
    """
    profile = reference.profile
    cache = os.path.join(profile, "cache")
    for folder in ("", "generated", "stored", "history"):
        os.makedirs(os.path.join(cache, folder), exist_ok=True)
    for name in os.listdir(cache):
        if name.startswith("channel_") and name.endswith(".m3u"):
            os.remove(os.path.join(cache, name))
    for folder in ("history", "distribution_stats"):
        if os.path.isdir(os.path.join(cache, folder)):
            for name in os.listdir(os.path.join(cache, folder)):
                os.remove(os.path.join(cache, folder, name))
    for number, text in m3us.items():
        with open(os.path.join(cache, "channel_%d.m3u" % number), "w", encoding="utf-8") as handle:
            handle.write(text)
    write_settings(os.path.join(profile, "settings2.xml"), settings2)
    reference.xbmcaddon.SETTINGS.clear()
    reference.xbmcaddon.SETTINGS.update(settings)
    reference.Globals.ADDON_SETTINGS.loadSettings()
    reference.items = items
    reference.salt = salt

    module = reference.ChannelListModule
    module.time = FakeTime(now)
    cl = module.ChannelList()
    overlay = Overlay()
    overlay.timeStarted = time_started
    cl.myOverlay = overlay
    random.seed(seed)
    channels = cl.setupList()

    from pr7tv.engine.config import read_settings_file
    state = []
    for channel in channels:
        state.append(dict(valid=channel.isValid, position=channel.playlistPosition,
                          offset=channel.showTimeOffset, played=channel.totalTimePlayed,
                          paused=channel.isPaused, mode=channel.mode, name=channel.name,
                          file=os.path.basename(channel.fileName)))
    m3u = {}
    for name in os.listdir(cache):
        if name.startswith("channel_") and name.endswith(".m3u"):
            with open(os.path.join(cache, name), encoding="utf-8") as handle:
                m3u[int(name[8:-4])] = handle.read()
    return {"channels": state, "settings2": read_settings_file(os.path.join(profile, "settings2.xml")),
            "settings": dict(reference.xbmcaddon.SETTINGS), "m3u": m3u}
