"""Kodi's modules (xbmc, xbmcaddon, xbmcgui, xbmcvfs) for Paragon Home outside Kodi, on a PR7-TV box.

The surface is what Paragon Home calls (the same its own tests stand in for: tests/kodistubs in its repository).
What only the television can answer goes over the bridge to the PR7-TV app (bridge.Client): JSON-RPC and builtins,
the home window's PTV.* properties, getCondVisibility / getInfoLabel, the player, notifications. The rest is local:

- settings: <storage>/.kodi/userdata/addon_data/<id>/settings.xml as Kodi keeps them (either format), over the
  add-on's own defaults (resources/settings.xml); Paragon TV's (script.paragontv) from PR7-TV's data folder;
- special:// paths: special://profile -> <storage>/.kodi/userdata, special://home -> <storage>/.kodi, with
  special://home/addons/script.paragon.home -> the add-on PR7-TV carries (pr7tv/paragonhome/addon);
- the Monitor: abortRequested when the runner is told to stop; onSettingsChanged when settings.xml changes;
- dialogs: notifications go to the television; the rest (Paragon Home's menus inside Kodi) answer "cancelled".
"""

import logging
import os
import re
import sys
import time
import types
import weakref
import xml.etree.ElementTree as ET

log = logging.getLogger("pr7tv.paragonhome")

HOME_ID = "script.paragon.home"
PARAGON_TV = "script.paragontv"
LEVELS = {0: logging.DEBUG, 1: logging.INFO, 2: logging.INFO, 3: logging.WARNING, 4: logging.ERROR, 5: logging.ERROR,
          6: logging.CRITICAL}


def read_settings(path):
    """{id: value} from a Kodi settings.xml, either format (value="" or the text); {} when missing."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return {}
    found = {}
    for match in re.finditer(r'<setting\s+id="([^"]*)"([^>]*?)(?:/>|>(.*?)</setting>)', text, re.S):
        value = re.search(r'value="([^"]*)"', match.group(2))
        raw = value.group(1) if value else (match.group(3) or "")
        found[match.group(1)] = (raw.replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">")
                                 .replace("&apos;", "'").replace("&amp;", "&"))
    return found


def defaults_of(addon_path):
    """The add-on's own defaults: resources/settings.xml's <setting id=... default=...>."""
    try:
        root = ET.parse(os.path.join(addon_path, "resources", "settings.xml")).getroot()
    except (OSError, ET.ParseError):
        return {}
    return {node.get("id"): node.get("default", "") for node in root.iter("setting") if node.get("id")}


def write_settings(path, values):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = ["<settings>"]
    for key in sorted(values):
        value = (str(values[key]).replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
                 .replace(">", "&gt;"))
        lines.append('    <setting id="%s" value="%s" />' % (key, value))
    lines.append("</settings>")
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    os.replace(temporary, path)


def build(bridge, storage, addon_path, ptv_data, stop):
    """The four modules, as {name: module}. bridge: a bridge.Client (or a stand-in with .call); storage: the box's
    /storage; addon_path: Paragon Home's folder; ptv_data: Paragon TV's data folder (PR7-TV's); stop: a
    threading.Event set when the runner is to stop."""
    userdata = os.path.join(storage, ".kodi", "userdata")
    profiles = {HOME_ID: os.path.join(userdata, "addon_data", HOME_ID), PARAGON_TV: ptv_data}
    # Paragon TV's folder: where LibreELEC had it, which the standalone box keeps (its logos are there)
    paths = {HOME_ID: addon_path, PARAGON_TV: os.path.join(storage, ".kodi", "addons", PARAGON_TV)}
    infos = {HOME_ID: {"id": HOME_ID, "name": "Paragon Home", "path": addon_path,
                       "profile": profiles[HOME_ID] + "/", "version": _version(addon_path)},
             PARAGON_TV: {"id": PARAGON_TV, "name": "Paragon TV", "path": paths[PARAGON_TV], "profile": ptv_data + "/",
                          "version": "PR7-TV"}}

    def translate(path):
        path = str(path)
        if not path.startswith("special://"):
            return path
        rest = path[len("special://"):]
        head, _, tail = rest.partition("/")
        if head == "home" and tail.startswith("addons/" + HOME_ID):
            return addon_path + tail[len("addons/" + HOME_ID):]
        if head in ("profile", "masterprofile", "userdata"):
            if tail.startswith("addon_data/" + PARAGON_TV):
                return ptv_data + tail[len("addon_data/" + PARAGON_TV):]
            return os.path.join(userdata, tail)
        if head == "home":
            return os.path.join(storage, ".kodi", tail)
        if head == "temp":
            return os.path.join("/tmp", tail)
        return os.path.join(storage, ".kodi", tail)

    # -- xbmc ------------------------------------------------------------------------------------------------------

    xbmc = types.ModuleType("xbmc")
    xbmc.LOGDEBUG, xbmc.LOGINFO, xbmc.LOGNOTICE, xbmc.LOGWARNING, xbmc.LOGERROR, xbmc.LOGSEVERE, xbmc.LOGFATAL = \
        0, 1, 2, 3, 4, 5, 6
    xbmc.LOGNONE = 7
    xbmc.log = lambda message, level=0: log.log(LEVELS.get(level, logging.INFO), "%s", message)
    xbmc.translatePath = translate
    xbmc.sleep = lambda millis: stop.wait(millis / 1000.0)
    xbmc.getIPAddress = _ip_address

    def execute_jsonrpc(request):
        import json
        try:
            asked = json.loads(request)
        except ValueError:
            return json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
        try:
            result = bridge.call("rpc", method=asked.get("method"), params=asked.get("params"))
            return json.dumps({"jsonrpc": "2.0", "id": asked.get("id"), "result": result})
        except OSError as error:
            return json.dumps({"jsonrpc": "2.0", "id": asked.get("id"),
                               "error": {"code": -32100, "message": str(error)}})

    def quietly(op, default, **fields):
        try:
            return bridge.call(op, **fields)
        except OSError as error:
            log.warning("%s %s: %s", op, fields, error)
            return default

    xbmc.executeJSONRPC = execute_jsonrpc
    xbmc.executebuiltin = lambda command, wait=False: quietly("builtin", None, command=command)
    xbmc.getCondVisibility = lambda condition: bool(quietly("cond", False, condition=condition))
    xbmc.getInfoLabel = lambda label: quietly("infolabel", "", label=label) or ""

    class Monitor:
        def __init__(self):
            self._settings_seen = _mtime(os.path.join(profiles[HOME_ID], "settings.xml"))
            monitors.add(self)

        def abortRequested(self):
            return stop.is_set()

        def waitForAbort(self, timeout=None):
            end = None if timeout is None else time.monotonic() + timeout
            while not stop.is_set():
                self._check_settings()
                left = 1.0 if end is None else min(1.0, end - time.monotonic())
                if left <= 0:
                    break
                stop.wait(left)
            return stop.is_set()

        def _check_settings(self):
            seen = _mtime(os.path.join(profiles[HOME_ID], "settings.xml"))
            if seen != self._settings_seen:
                self._settings_seen = seen
                try:
                    self.onSettingsChanged()
                except Exception as error:          # noqa: BLE001 - as Kodi: a callback's failure is logged
                    log.error("onSettingsChanged: %s", error)

        def onSettingsChanged(self):
            pass

        def onScreensaverActivated(self):
            pass

        def onScreensaverDeactivated(self):
            pass

        def onNotification(self, sender, method, data):
            pass

    monitors = weakref.WeakSet()
    players = weakref.WeakSet()

    class InfoTag:
        def __init__(self, title):
            self._title = title

        def getTitle(self):
            return self._title

    class Player:
        def __init__(self, *args):
            for arg in args:
                if not isinstance(arg, int):
                    raise TypeError("an integer is required")      # Krypton's binding, as the stubs say
            players.add(self)

        def _ask(self, what):
            return quietly("player", None, what=what)

        def isPlaying(self):
            return bool(self._ask("isPlaying"))

        def isPlayingVideo(self):
            return bool(self._ask("isPlayingVideo"))

        def isPlayingAudio(self):
            return bool(self._ask("isPlayingAudio"))

        def _playing_or_raise(self, what):
            value = self._ask(what)
            if value is None:
                raise RuntimeError("Kodi is not playing any file")
            return value

        def getPlayingFile(self):
            return self._playing_or_raise("getPlayingFile")

        def getVideoInfoTag(self):
            return InfoTag(self._playing_or_raise("title"))

        def getTime(self):
            return float(self._playing_or_raise("getTime"))

        def getTotalTime(self):
            return float(self._playing_or_raise("getTotalTime"))

        def onPlayBackStarted(self):
            pass

        def onAVStarted(self):
            pass

        def onPlayBackPaused(self):
            pass

        def onPlayBackResumed(self):
            pass

        def onPlayBackStopped(self):
            pass

        def onPlayBackEnded(self):
            pass

    xbmc.Monitor = Monitor
    xbmc.Player = Player
    xbmc.PLAYLIST_MUSIC, xbmc.PLAYLIST_VIDEO = 0, 1

    callbacks = {"started": ("onPlayBackStarted", "onAVStarted"), "paused": ("onPlayBackPaused",),
                 "resumed": ("onPlayBackResumed",), "stopped": ("onPlayBackStopped",), "ended": ("onPlayBackEnded",)}

    def deliver(event):
        """An event from the app: the players' callbacks, as Kodi calls them."""
        if event.get("event") != "playback":
            return
        for player in list(players):
            for name in callbacks.get(event.get("what"), ()):
                try:
                    getattr(player, name)()
                except Exception as error:          # noqa: BLE001
                    log.error("%s: %s", name, error)

    # -- xbmcaddon ---------------------------------------------------------------------------------------------------

    xbmcaddon = types.ModuleType("xbmcaddon")

    class Addon:
        def __init__(self, id=None):              # noqa: A002 - Kodi's keyword
            self._id = id or HOME_ID
            if self._id not in infos:
                raise RuntimeError('Addon "%s" is not installed' % self._id)

        def _file(self):
            return os.path.join(profiles[self._id], "settings.xml")

        def _values(self):
            values = defaults_of(paths[self._id]) if self._id == HOME_ID else {}
            values.update(read_settings(self._file()))
            if self._id == PARAGON_TV:
                values.update(read_settings(os.path.join(ptv_data, "settings.xml")))
            return values

        def getSetting(self, key):
            return self._values().get(key, "")

        def getSettingBool(self, key):
            return self.getSetting(key).lower() == "true"

        def getSettingInt(self, key):
            try:
                return int(float(self.getSetting(key)))
            except ValueError:
                return 0

        def getSettingString(self, key):
            return self.getSetting(key)

        def setSetting(self, key, value):
            values = read_settings(self._file())
            values[key] = value
            write_settings(self._file(), values)

        def getAddonInfo(self, key):
            return infos[self._id].get(key, "")

        def getLocalizedString(self, number):
            return ""

        def openSettings(self):
            log.info("%s's settings can't be opened here", self._id)

    xbmcaddon.Addon = Addon

    # -- xbmcgui ---------------------------------------------------------------------------------------------------

    xbmcgui = types.ModuleType("xbmcgui")
    (xbmcgui.INPUT_ALPHANUM, xbmcgui.INPUT_NUMERIC, xbmcgui.INPUT_DATE, xbmcgui.INPUT_TIME, xbmcgui.INPUT_IPADDRESS,
     xbmcgui.INPUT_PASSWORD) = range(6)
    xbmcgui.NOTIFICATION_INFO, xbmcgui.NOTIFICATION_WARNING, xbmcgui.NOTIFICATION_ERROR = "info", "warning", "error"
    xbmcgui.getCurrentWindowId = lambda: int(quietly("window", 10000, which="window") or 10000)
    xbmcgui.getCurrentWindowDialogId = lambda: int(quietly("window", 9999, which="dialog") or 9999)

    class Window:
        local = {}

        def __init__(self, window_id=10000):
            self._id = window_id

        def getProperty(self, name):
            if self._id == 10000 and str(name).startswith("PTV."):
                return quietly("property", "", window=self._id, name=name) or ""
            return Window.local.get((self._id, name), "")

        def setProperty(self, name, value):
            Window.local[(self._id, name)] = value

        def clearProperty(self, name):
            Window.local.pop((self._id, name), None)

    class Dialog:
        def notification(self, heading, message, icon="", time=5000, sound=True):  # noqa: A002
            quietly("notify", None, heading=heading, message=message, seconds=time / 1000.0)

        def ok(self, heading, *lines):
            quietly("notify", None, heading=heading, message=" ".join(lines), seconds=5)
            return True

        def select(self, heading, options, *args, **kwargs):
            return -1

        def multiselect(self, heading, options, *args, **kwargs):
            return None

        def yesno(self, heading, *args, **kwargs):
            return False

        def input(self, heading, default="", *args, **kwargs):
            return ""

        def numeric(self, kind, heading, default=""):
            return ""

    class DialogProgress:
        def create(self, heading, *lines):
            pass

        def update(self, percent=0, *lines):
            pass

        def iscanceled(self):
            return stop.is_set()

        def close(self):
            pass

    class DialogProgressBG(DialogProgress):
        def isFinished(self):
            return True

    class ListItem:
        def __init__(self, label="", label2="", *args, **kwargs):
            self._label, self._label2, self._properties = label, label2, {}

        def getLabel(self):
            return self._label

        def setProperty(self, key, value):
            self._properties[key] = value

        def getProperty(self, key):
            return self._properties.get(key, "")

        def setArt(self, art):
            pass

    xbmcgui.Window, xbmcgui.Dialog, xbmcgui.DialogProgress, xbmcgui.DialogProgressBG, xbmcgui.ListItem = \
        Window, Dialog, DialogProgress, DialogProgressBG, ListItem

    # -- xbmcvfs ---------------------------------------------------------------------------------------------------

    xbmcvfs = types.ModuleType("xbmcvfs")
    xbmcvfs.translatePath = translate
    xbmcvfs.exists = lambda path: os.path.exists(translate(path))

    def delete(path):
        try:
            os.remove(translate(path))
            return True
        except OSError:
            return False

    def mkdirs(path):
        try:
            os.makedirs(translate(path), exist_ok=True)
            return True
        except OSError:
            return False

    def copy(source, target):
        import shutil
        try:
            shutil.copyfile(translate(source), translate(target))
            return True
        except OSError:
            return False

    def listdir(path):
        real = translate(path)
        dirs, files = [], []
        try:
            for name in sorted(os.listdir(real)):
                (dirs if os.path.isdir(os.path.join(real, name)) else files).append(name)
        except OSError:
            pass
        return dirs, files

    class Stat:
        def __init__(self, path):
            self._stat = os.stat(translate(path))

        def st_size(self):
            return self._stat.st_size

        def st_mtime(self):
            return int(self._stat.st_mtime)

    class File:
        def __init__(self, path, mode="r"):
            real = translate(path)
            self._handle = open(real, "wb" if "w" in mode else "rb")

        def read(self, count=None):
            data = self._handle.read() if count is None else self._handle.read(count)
            return data.decode("utf-8", "replace")

        def readBytes(self, count=None):
            return self._handle.read() if count is None else self._handle.read(count)

        def write(self, data):
            self._handle.write(data.encode("utf-8") if isinstance(data, str) else data)
            return True

        def size(self):
            here = self._handle.tell()
            self._handle.seek(0, 2)
            size = self._handle.tell()
            self._handle.seek(here)
            return size

        def seek(self, offset, whence=0):
            return self._handle.seek(offset, whence)

        def close(self):
            self._handle.close()

    xbmcvfs.delete, xbmcvfs.mkdirs, xbmcvfs.mkdir, xbmcvfs.copy, xbmcvfs.listdir, xbmcvfs.Stat, xbmcvfs.File = \
        delete, mkdirs, mkdirs, copy, listdir, Stat, File
    xbmcvfs.rename = lambda a, b: (os.replace(translate(a), translate(b)) or True)

    modules = {"xbmc": xbmc, "xbmcaddon": xbmcaddon, "xbmcgui": xbmcgui, "xbmcvfs": xbmcvfs}
    return modules, deliver


def install(modules):
    sys.modules.update(modules)


def _mtime(path):
    try:
        return os.stat(path).st_mtime
    except OSError:
        return None


def _version(addon_path):
    try:
        text = open(os.path.join(addon_path, "addon.xml"), encoding="utf-8").read()
    except OSError:
        return ""
    match = re.search(r'<addon[^>]*\sversion="([^"]+)"', text)
    return match.group(1) if match else ""


def _ip_address():
    import socket
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("10.255.255.255", 1))
        address = probe.getsockname()[0]
        probe.close()
        return address
    except OSError:
        return "127.0.0.1"

