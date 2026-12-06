"""Paragon TV's own guide (EPGWindow), run here next to PR7-TV's.

Kodi's window, buttons and images are stood in for by plain objects that keep
what they're given (position, width, label, text, image), the skin controls
the guide measures (rows 111-115, time bar 120) by their places in
script.paragontv.EPG.xml, the player by a fixed item and position, and the
clock by a fixed time. Its background loads (artwork, taglines) run at once.
"""

import importlib
import sys
import threading

from reference_ptv import LIB, STUBS

GEOMETRY = {111: (305, 277, 1800, 80), 112: (305, 359, 1800, 80), 113: (305, 444, 1800, 80),
            114: (305, 529, 1800, 80), 115: (305, 614, 1800, 80), 120: (388, 197, 32, 580)}


class Control:
    _next = 1000

    def __init__(self, x=0, y=0, w=0, h=0, label="", *args, **kwargs):
        Control._next += 1
        self.id = Control._next
        self.x, self.y, self.w, self.h = x, y, w, h
        self.label, self.text, self.image = label, "", ""

    def getPosition(self):
        return self.x, self.y

    def setPosition(self, x, y):
        self.x, self.y = x, y

    def getWidth(self):
        return self.w

    def getHeight(self):
        return self.h

    def getId(self):
        return self.id

    def setLabel(self, label):
        self.label = label

    def getLabel(self):
        return self.label

    def getLabel2(self):
        return ""

    def setText(self, text):
        self.text = text

    def setImage(self, path):
        self.image = path

    def setVisible(self, visible):
        pass


class Window:
    """xbmcgui.WindowXMLDialog. EPGWindow doesn't call its __init__, so it's set up in __new__."""

    def __new__(cls, *args, **kwargs):
        self = super().__new__(cls)
        self.controls = {}
        self.added = []
        self.focus = None
        self.closed = False
        return self

    def getControl(self, cid):
        if cid not in self.controls:
            self.controls[cid] = Control(*GEOMETRY.get(cid, (0, 0, 0, 0)))
        return self.controls[cid]

    def addControl(self, control):
        self.added.append(control)

    def addControls(self, controls):
        self.added.extend(controls)

    def removeControl(self, control):
        if control in self.added:
            self.added.remove(control)

    def removeControls(self, controls):
        for control in controls:
            self.removeControl(control)

    def setFocus(self, control):
        self.focus = control

    def close(self):
        self.closed = True


class Now:
    """The add-on's clock: time.time() fixed; everything else the real module."""

    def __init__(self, module, now):
        self._module = module
        self.now = now

    def time(self):
        return self.now

    def __getattr__(self, name):
        return getattr(self._module, name)


class RunNow:
    """threading.Timer that runs the function straight away."""

    def __init__(self, interval, function, args=(), kwargs=None):
        self.function, self.args, self.kwargs = function, args, kwargs or {}
        self.name, self.daemon = "", True

    def start(self):
        self.function(*self.args, **self.kwargs)

    def cancel(self):
        pass


class Threading:
    """The threading module, with Timer running at once."""
    Timer = RunNow

    def __getattr__(self, name):
        return getattr(threading, name)


class Overlay:
    """What the guide reads from Paragon TV's Overlay."""

    def __init__(self, channels, current):
        self.channels = channels
        self.maxChannels = len(channels)
        self.currentChannel = current
        self.hideShortItems = False
        self.shortItemLength = 0
        self.newChannel = 0
        self.sleepTimeValue = 0

    def fixChannel(self, channel, increasing=True):
        while channel < 1 or channel > self.maxChannels:
            if channel < 1:
                channel = self.maxChannels + channel
            if channel > self.maxChannels:
                channel -= self.maxChannels
        direction = 1 if increasing else -1
        if self.channels[channel - 1].isValid is False:
            checked = 0
            while checked < self.maxChannels:
                channel += direction
                checked += 1
                if channel < 1:
                    channel = self.maxChannels
                elif channel > self.maxChannels:
                    channel = 1
                if self.channels[channel - 1].isValid:
                    return channel
            return self.currentChannel
        return channel

    def startSleepTimer(self):
        pass


def load_epg(reference):
    """The EPGWindow module, with Kodi's window classes stood in for."""
    for path in (STUBS, LIB):
        if path not in sys.path:
            sys.path.insert(0, path)
    import xbmc
    import xbmcgui
    xbmcgui.WindowXMLDialog = Window
    xbmcgui.ControlButton = Control
    xbmcgui.ControlImage = Control
    xbmc.skinHasImage = lambda path: False
    xbmc.getSkinDir = lambda: "default"
    xbmc.PLAYLIST_MUSIC = 0
    sys.modules.pop("EPGWindow", None)
    module = importlib.import_module("EPGWindow")
    module.threading = Threading()
    return module


class OldGuide:
    """One Paragon TV guide on these channels, at `now`."""

    def __init__(self, module, reference, channels, current, playing_index, position, now, settings, logos):
        import time as real_time
        import xbmc
        import xbmcaddon
        self.module = module
        module.time = Now(real_time, now)
        xbmcaddon.SETTINGS.clear()
        xbmcaddon.SETTINGS.update(settings)

        class PlayList:
            def __init__(self, kind):
                pass

            def getposition(self):
                return playing_index

            def getitem(self, index):
                return None

        class Player:
            def isPlaying(self):
                return True

            def getTime(self):
                return position

        xbmc.PlayList = PlayList
        self.overlay = Overlay(channels, current)
        window = module.EPGWindow()
        window.MyOverlayWindow = self.overlay
        window.channelLogos = logos
        window._player = Player()
        self.window = window
        self.notifications = []
        import xbmcgui

        class Dialog:
            def notification(inner, heading, message, icon="", time=0, sound=True):
                self.notifications.append((message, icon))

        xbmcgui.Dialog = Dialog

    def state(self):
        w = self.window
        rows = []
        for row in range(5):
            rows.append([(int(b.x), int(b.w), b.label) for b in w.channelButtons[row]])
        labels = {cid: w.getControl(cid) for cid in (101, 102, 103, 500, 501, 502, 503)}
        names = [w.getControl(301 + i).label for i in range(5)]
        numbers = [w.getControl(311 + i).label for i in range(5)]
        logos = [w.getControl(321 + i).image for i in range(5)]
        return {
            "rows": rows, "focus": (w.focusRow, w.focusIndex), "focus_time": w.focusTime,
            "shown": w.shownTime, "times": [labels[101].label, labels[102].label, labels[103].label],
            "names": names, "numbers": numbers, "logos": logos, "bar": int(w.currentTimeBar.x),
            "info": (labels[500].label, labels[501].label, labels[502].text, labels[503].image),
        }
