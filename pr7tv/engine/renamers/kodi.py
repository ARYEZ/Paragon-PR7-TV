"""Stand-ins for the Kodi modules the NFO renamers use, over an ordinary folder (Kodi 17's behaviour).

xbmcvfs.File(path).read() gives the file's bytes (the scripts decode them, as they did Kodi's Python 2
str); exists / listdir ((folders, files), by name) / rename on the folder; translatePath leaves a path as it
is. xbmc.log goes to the log; executebuiltin and sleep do nothing (the scripts only call them from main(),
which isn't used). xbmcgui / xbmcaddon are there for their imports.
"""

import logging
import os
import types

log = logging.getLogger("pr7tv.renamers")


class _File:
    def __init__(self, path, mode="r"):
        self._path = path

    def read(self):
        with open(self._path, "rb") as handle:
            return handle.read()

    def close(self):
        pass


def _listdir(path):
    dirs, files = [], []
    try:
        for name in sorted(os.listdir(path)):
            (dirs if os.path.isdir(os.path.join(path, name)) else files).append(name)
    except OSError as error:
        log.error("can't list %s: %s", path, error)
    return dirs, files


def _rename(src, dst):
    try:
        os.rename(src, dst)
        return True
    except OSError as error:
        log.error("can't rename %s: %s", src, error)
        return False


xbmcvfs = types.ModuleType("xbmcvfs")
xbmcvfs.File = _File
xbmcvfs.exists = lambda path: os.path.exists(path)
xbmcvfs.listdir = _listdir
xbmcvfs.rename = _rename
xbmcvfs.translatePath = lambda path: path

xbmc = types.ModuleType("xbmc")
xbmc.LOGDEBUG, xbmc.LOGINFO, xbmc.LOGNOTICE, xbmc.LOGWARNING, xbmc.LOGERROR = 0, 1, 2, 3, 4
xbmc.log = lambda message, level=0: log.info(message) if level >= 4 else log.debug(message)
xbmc.executebuiltin = lambda command: None
xbmc.sleep = lambda ms: None

xbmcgui = types.ModuleType("xbmcgui")
xbmcaddon = types.ModuleType("xbmcaddon")

MODULES = {"xbmc": xbmc, "xbmcvfs": xbmcvfs, "xbmcgui": xbmcgui, "xbmcaddon": xbmcaddon}
