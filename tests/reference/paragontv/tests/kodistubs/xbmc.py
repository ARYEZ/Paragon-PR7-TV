# -*- coding: utf-8 -*-
"""Minimal xbmc stub, enough to import and drive the add-on off-device."""

import json
import os
import tempfile

LOGDEBUG = 0
LOGINFO = 1
LOGNOTICE = 2
LOGWARNING = 3
LOGERROR = 4

LOG_LINES = []

def _profile():
    """Where the add-on's profile is, according to the other stub.

    Asked rather than declared. Kodi has exactly one answer to this, and two
    stubs with two answers is a way for a test to read a different directory
    from the one the code under test wrote to -- which is what happened here:
    this module named one temporary directory and xbmcaddon named another, so
    a suite that passed hid a real path bug.

    Imported inside the call so the two modules do not import each other at
    load time.
    """
    import xbmcaddon

    return xbmcaddon._PROFILE

COND_VISIBILITY = {}


def log(message, level=LOGDEBUG):
    LOG_LINES.append((level, message))


def makeLegalFilename(path):
    """Krypton keeps this on xbmc; Kodi 19 moved it to xbmcvfs.

    Enough of it to be the same shape: the real one strips characters a
    filesystem will not take.
    """
    import re as _re

    head, tail = os.path.split(path)
    return os.path.join(head, _re.sub(r'[<>:"|?*]', '_', tail))


def validatePath(path):
    """Also moved to xbmcvfs in Kodi 19."""
    return path


def translatePath(path):
    if path.startswith('special://profile'):
        return _profile()
    return path


# What getInfoLabel answers with. A test sets what Kodi would say.
info_labels = {}


def getInfoLabel(name):
    return info_labels.get(name, '')


# Every JSON-RPC request the code under test made, newest last, as dicts.
rpc_calls = []

# What executeJSONRPC answers with, by method name. A test sets what Kodi
# would say; anything not named here comes back as a bare success, which is
# what the Input.* methods really answer with.
rpc_results = {}

# Methods that should come back as an error, by name -- for testing what the
# remote does when Kodi refuses.
rpc_errors = {}


def executeJSONRPC(request):
    """Kodi's JSON-RPC, in process.

    The real one is synchronous and returns a JSON string, which is what makes
    it usable from the service loop without a socket in sight.
    """
    try:
        payload = json.loads(request)
    except (ValueError, TypeError):
        return json.dumps({'jsonrpc': '2.0', 'id': None,
                           'error': {'code': -32700, 'message': 'Parse error'}})

    rpc_calls.append(payload)
    method = payload.get('method')

    if method in rpc_errors:
        return json.dumps({'jsonrpc': '2.0', 'id': payload.get('id'),
                           'error': rpc_errors[method]})

    result = rpc_results.get(method, 'OK')
    return json.dumps({'jsonrpc': '2.0', 'id': payload.get('id'),
                       'result': result})


def reset_rpc():
    del rpc_calls[:]
    del BUILTINS[:]
    rpc_results.clear()
    rpc_errors.clear()


def getCondVisibility(condition):
    return bool(COND_VISIBILITY.get(condition, False))


# What Kodi reports as this box's address. A test that wants to see the web
# remote's address line can set it; the default is the answer a box with no
# network would give.
IP_ADDRESS = '192.168.1.50'


def getIPAddress():
    return IP_ADDRESS


def sleep(millis):
    import time
    time.sleep(millis / 1000.0)


class Monitor(object):
    def __new__(cls, *args, **kwargs):
        # Krypton's Monitor() takes no arguments, and like Player it parses
        # them in the base type. Guarded here for the same reason.
        if args or kwargs:
            raise TypeError('function takes exactly 0 arguments')
        return object.__new__(cls)

    def __init__(self):
        self._abort = False

    def abortRequested(self):
        return self._abort

    def waitForAbort(self, timeout=0):
        import time
        time.sleep(min(timeout, 0.01))
        return self._abort

    def onSettingsChanged(self):
        pass


class Player(object):
    playing_video = False
    playing_audio = False

    def __new__(cls, *args, **kwargs):
        # Krypton's binding declares Player(int playerCore) and parses the
        # constructor arguments in the base type's tp_new -- that is, before
        # any subclass __init__ runs. So `GoveePlayer(service)` raises
        # "an integer is required" with no subclass frame in the traceback.
        # Validating in __new__ rather than __init__ is what makes this stub
        # reproduce that, instead of letting Python's normal override
        # semantics hide it.
        for arg in args:
            if not isinstance(arg, int):
                raise TypeError('an integer is required')
        return object.__new__(cls)

    def isPlaying(self):
        return self.playing_video or self.playing_audio

    def isPlayingVideo(self):
        return self.playing_video

    def isPlayingAudio(self):
        return self.playing_audio

    # What the web remote reads off the player. Class attributes so a test
    # sets them once for every Player() the code under test constructs, which
    # is how the real one behaves -- there is only ever one player.
    playing_file = ''
    playing_title = ''
    elapsed = 0.0
    total = 0.0

    def getPlayingFile(self):
        if not self.isPlaying():
            raise RuntimeError('Kodi is not playing any file')
        return self.playing_file

    def getVideoInfoTag(self):
        if not self.isPlaying():
            raise RuntimeError('Kodi is not playing any file')
        return _InfoTag(self.playing_title)

    def getTime(self):
        if not self.isPlaying():
            raise RuntimeError('Kodi is not playing any file')
        return self.elapsed

    def getTotalTime(self):
        if not self.isPlaying():
            raise RuntimeError('Kodi is not playing any file')
        return self.total


class _InfoTag(object):
    def __init__(self, title):
        self._title = title

    def getTitle(self):
        return self._title


# Every builtin the code under test asked Kodi to run, newest last.
BUILTINS = []


def executebuiltin(command):
    BUILTINS.append(command)
    LOG_LINES.append((LOGDEBUG, 'builtin: %s' % command))
