# -*- coding: utf-8 -*-
#   Copyright (C) 2025 Aryez
#
#
# This file is part of Paragon TV.
#
# Paragon TV is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# Paragon TV is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Paragon TV.  If not, see <http://www.gnu.org/licenses/>.

import collections
import datetime
import os
import re
import threading
import time
import traceback
import unicodedata
import xml.etree.ElementTree as ET

try:
    import html  # Python 3
except ImportError:
    import HTMLParser  # Python 2
    html = HTMLParser.HTMLParser()  # html.unescape() exists on the instance

import xbmc
import xbmcvfs
# Kodi 19 moved these three from xbmc to xbmcvfs. This add-on targets
# Krypton, where they are still on xbmc and xbmcvfs has no such names -- so
# call sites written the Kodi 19 way raise AttributeError there. Named once
# here, they work on both, and the whole set is done at once rather than
# waiting for each to surface on the television in turn.
for _moved in ("translatePath", "makeLegalFilename", "validatePath"):
    if not hasattr(xbmcvfs, _moved) and hasattr(xbmc, _moved):
        setattr(xbmcvfs, _moved, getattr(xbmc, _moved))
del _moved
import xbmcaddon
import xbmcgui
import Globals
from FileAccess import FileAccess
from Globals import *

ADDON_SETTINGS = xbmcaddon.Addon(id="script.paragontv")

# Keyword lists for classifying a channel as music vs video, hoisted to module
# scope so they are not re-allocated on every isMusicChannel()/setButtons()/
# setShowInfo() call (these run per keypress and per grid cell).
VIDEO_EXCLUDE_KEYWORDS = (
    "documentary", "performance", "concert", "tv", "video", "visual",
    "show", "series", "movie", "movies", "film", "films", "cinema",
)
MUSIC_KEYWORDS = (
    "music", "radio", "genre", "eighties", "nineties", "seventies",
    "rock", "pop", "jazz", "blues", "metal", "country", "classical",
    "dance", "electronic", "hip hop", "r&b", "soul", "disco",
)

# True on Python 2 (Krypton), False on Python 3. On Py2 the native str type is
# bytes; on Py3 it is unicode text.
PY2 = str is bytes


def to_kodi_str(value):
    """Coerce text/paths to the native str that Kodi's setLabel/setText/setImage
    expect: a utf-8 byte-str on Python 2 (Krypton), a unicode str on Python 3.

    The crash this guards against: on Py2, passing a unicode object that holds
    a non-ASCII character (e.g. an accented folder name) to setImage/setLabel
    makes Kodi try to encode it as ASCII, raising UnicodeEncodeError. Encoding
    it to utf-8 bytes first avoids that. A value already in the right form
    passes through unchanged, so this is a no-op for the common case.
    """
    if value is None:
        return ""
    try:
        if PY2:
            if isinstance(value, unicode):  # noqa: F821 - Py2-only builtin
                return value.encode("utf-8")
            return value
        if isinstance(value, bytes):
            return value.decode("utf-8", "ignore")
        return value
    except Exception:
        return value


# clean_display_text() is a pure function of its argument, and the guide asks it
# about the same titles over and over (every grid cell on every rebuild, every
# keypress). Results are memoized here, keyed by (type, value) so a byte-str
# and an equal unicode string -- equal and same-hashed on Python 2 -- never
# share an entry. Cleared wholesale when full; dict get/set are atomic, so the
# background slow-info thread can share it.
_CLEAN_CACHE = {}
_CLEAN_CACHE_MAX = 2000


def clean_display_text(text):
    """Memoized _clean_display_text_uncached(); see there for what it does."""
    if not text:
        return text
    try:
        key = (type(text), text)
        hit = _CLEAN_CACHE.get(key, _CLEAN_MISSING)
    except TypeError:  # unhashable -- not a string; nothing to memoize
        return _clean_display_text_uncached(text)
    if hit is not _CLEAN_MISSING:
        return hit
    result = _clean_display_text_uncached(text)
    if len(_CLEAN_CACHE) >= _CLEAN_CACHE_MAX:
        _CLEAN_CACHE.clear()
    _CLEAN_CACHE[key] = result
    return result


_CLEAN_MISSING = object()


def _clean_display_text_uncached(text):
    """Scrub EPG metadata (show title / episode title / plot) of the illegal,
    unwanted characters and icons that leak in from Sonarr/Radarr/NFO sources.

    This mirrors the channel-99 text cleanup: repair mojibake (double-encoded
    utf-8, where an accented letter shows up as two garbled chars), decode HTML
    entities, normalize the typographic punctuation the skin font cannot draw
    (smart quotes, dashes, ellipses), flatten accented letters to plain ASCII
    (e-acute -> e), and drop emoji, symbols and control characters. Returns a
    native str safe to pass to setLabel/setText. Image paths must NOT be
    passed through this.
    """
    if not text:
        return text
    try:
        # 1. Work in unicode.
        if isinstance(text, bytes):
            text = text.decode("utf-8", "ignore")

        # 2. Repair mojibake, but only when the tell-tale markers are present
        #    and the round-trip actually succeeds, so correct text is never
        #    corrupted. cp1252 is tried first because the smart-quote/apostrophe
        #    family of mojibake comes from Windows-1252 (its euro/trademark/
        #    smart-quote bytes sit above latin-1's range); latin-1 is the
        #    fallback for the plain accented case. This rescues punctuation that
        #    would otherwise be stripped to spaces below. Markers: U+00C3 and
        #    U+00C2 (lead bytes of a mis-decoded 2-byte utf-8 sequence) and
        #    U+00E2 U+20AC (start of the mis-decoded 3-byte punctuation set).
        if any(m in text for m in (u"\u00c3", u"\u00c2", u"\u00e2\u20ac")):
            for _codec in ("cp1252", "latin-1"):
                try:
                    text = text.encode(_codec).decode("utf-8")
                    break
                except (UnicodeEncodeError, UnicodeDecodeError, LookupError):
                    continue

        # 3. Decode HTML entities ("&amp;" -> "&", "&#39;" -> "'").
        try:
            text = html.unescape(text)
        except Exception:
            pass

        # 4. Normalize typographic punctuation to ASCII equivalents. Keys are
        #    \u escapes to keep this source file pure ASCII.
        punct = {
            u"\u2013": "-", u"\u2014": "--", u"\u2212": "-",
            u"\u2018": "'", u"\u2019": "'", u"\u201a": "'", u"\u201b": "'",
            u"\u201c": '"', u"\u201d": '"', u"\u201e": '"', u"\u201f": '"',
            u"\u2032": "'", u"\u2033": '"',
            u"\u2039": "'", u"\u203a": "'", u"\u00ab": '"', u"\u00bb": '"',
            u"\u2026": "...", u"\u2022": "*", u"\u00a0": " ",
            u"\u00b0": " degrees", u"\u00d7": "x", u"\u00f7": "/",
        }
        for ch, rep in punct.items():
            text = text.replace(ch, rep)

        # 5. Flatten remaining accented letters to ASCII via canonical
        #    decomposition (e-acute -> "e" + combining accent), then drop
        #    whatever is still non-ASCII (emoji, symbols, icons) and control
        #    characters.
        try:
            text = unicodedata.normalize("NFKD", text)
        except Exception:
            pass
        out = []
        for ch in text:
            o = ord(ch)
            if o in (9, 10, 13):          # tab/newline -> space
                out.append(" ")
            elif 32 <= o < 127:           # printable ASCII
                out.append(ch)
            elif unicodedata.combining(ch):
                # Combining diacritical mark left over from NFKD decomposition.
                # Drop it so an accented letter becomes its base letter with no
                # trailing space that would split a word.
                continue
            else:                         # emoji, symbols, icons -> space
                out.append(" ")
        text = "".join(out)

        # 6. Collapse whitespace.
        text = re.sub(r"\s+", " ", text).strip()

        # 7. On Py2 hand back a byte-str (text is ASCII-only now).
        if PY2 and isinstance(text, unicode):  # noqa: F821 - Py2-only builtin
            text = text.encode("ascii", "ignore")
        return text
    except Exception:
        return text


# Marks "not in the cache" for _BoundedCache.get(), so a cached "" or None
# value is still a hit.
_MISSING = object()


class _BoundedCache(object):
    """A small dict with a hard size cap and true oldest-first eviction.

    The EPG caches used to trim themselves with list(d.keys())[:n], which on
    Python 2 (Krypton) evicts arbitrary entries -- dict order is not insertion
    order there -- including, at times, the entry that was just added. They are
    also written from the background slow-info thread while the UI thread reads
    them, so a separate "key in d" then "d[key]" could race an eviction and
    raise KeyError on the keypress path. This keeps insertion order in a deque,
    evicts at insert time under a lock, and offers get() so a read is one
    atomic lookup.
    """

    def __init__(self, maxSize):
        self.maxSize = maxSize
        self._data = {}
        self._order = collections.deque()
        self._lock = threading.Lock()

    def get(self, key, default=None):
        return self._data.get(key, default)

    def __contains__(self, key):
        return key in self._data

    def __getitem__(self, key):
        return self._data[key]

    def __len__(self):
        return len(self._data)

    def __setitem__(self, key, value):
        with self._lock:
            if key not in self._data:
                self._order.append(key)
            self._data[key] = value
            while len(self._order) > self.maxSize:
                self._data.pop(self._order.popleft(), None)

    def clear(self):
        with self._lock:
            self._data.clear()
            self._order.clear()


class EPGWindow(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        self.focusRow = 0
        self.focusIndex = 0
        self.focusTime = 0
        self.focusEndTime = 0
        self.shownTime = 0
        self.centerChannel = 0
        self.rowCount = 5
        self.channelButtons = [None] * self.rowCount
        self.buttonCache = []
        self.actionSemaphore = threading.BoundedSemaphore()
        self.lastActionTime = time.time()
        self.channelLogos = ""
        self.textcolor = "FFFFFFFF"
        self.shadowcolor = "00000000"
        self.focusedcolor = "FF7d7d7d"
        self.clockMode = 0
        self.textfont = "fontsize_22"

        # Artwork caching
        self.maxCacheSize = 100  # Maximum number of cached artwork paths
        # Keyed {(channelIndex, position, itemFilename): artwork_path}. The
        # item's filename is part of the key because this window (and so the
        # cache) lives for the whole session while the channel thread rebuilds
        # playlists between EPG opens -- the same (channel, position) can be a
        # different programme later, and without the filename it would be
        # shown the previous programme's artwork/tagline/plot.
        self.artworkCache = _BoundedCache(self.maxCacheSize)

        # Responsiveness caches. setShowInfo() runs on every arrow-key press,
        # and it used to read NFO taglines and probe artwork over NFS on the UI
        # thread every time -- which, combined with the drop-on-busy semaphore
        # in onAction, meant keypresses were swallowed while that I/O blocked.
        # These caches avoid re-reading the network for cells already seen, and
        # the slow first-visit I/O is pushed onto a background thread (see
        # setShowInfo / _loadSlowInfo) guarded by an info token so a result for
        # a cell you have already navigated away from is discarded.
        # {(channelIndex, plpos, itemFilename): tagline or ""}
        self.taglineCache = _BoundedCache(self.maxCacheSize)
        # {(channelIndex, plpos, itemFilename): audio NFO plot or ""}
        self.musicPlotCache = _BoundedCache(self.maxCacheSize)
        self.channelTypeCache = {}   # {channelNumber: int type or None}
        self.logoPathCache = {}      # {channelNumber: resolved EPG logo path}
        self._infoToken = 0          # bumped on every setShowInfo call
        # {channelIndex: (channel, playlist, size, firstItem, lastItem,
        #                 {rawIndex: duration})} -- see _durationLookup.
        self._durationCache = {}
        # Per-open caches, reset in onInit (see there).
        self._rowSigs = [None] * self.rowCount   # see _rowSignature
        self._rowOk = False
        self._ctrlCache = {}
        self._geomCache = {}
        self._labelCache = {}
        self._taglineByChan = {}
        self._showEpgLogo = None     # ShowEpgLogo setting, read once per open
        # One Player for the window's life instead of a new xbmc.Player() (a
        # callback registration in Kodi) for every grid row and lookup.
        self._player = None
        self._alive = True           # False once the EPG is closing
        # Debounce for the background slow-info load: while the user is holding
        # an arrow key and scrolling quickly, each keypress reschedules this
        # timer, so the NFS tagline/artwork load only fires for the cell they
        # actually settle on -- intermediate cells never trigger network I/O.
        self._slowInfoTimer = None
        self.slowInfoDebounce = 0.15  # seconds of stillness before loading

        # Set media path.
        if os.path.exists(
            xbmcvfs.translatePath(
                os.path.join(CWD, "resources", "skins", xbmc.getSkinDir(), "media")
            )
        ):
            self.mediaPath = xbmcvfs.translatePath(
                os.path.join(
                    CWD, "resources", "skins", xbmc.getSkinDir(), "media" + "/"
                )
            )
        else:
            self.mediaPath = xbmcvfs.translatePath(
                os.path.join(CWD, "resources", "skins", "default", "media" + "/")
            )

        self.log("Media Path is " + self.mediaPath)

        # Use the given focus and non-focus textures if they exist.  Otherwise use the defaults.
        if xbmc.skinHasImage(self.mediaPath + BUTTON_FOCUS):
            self.textureButtonFocus = self.mediaPath + BUTTON_FOCUS
        else:
            self.textureButtonFocus = "button-focus.png"

        if xbmc.skinHasImage(self.mediaPath + BUTTON_NO_FOCUS):
            self.textureButtonNoFocus = self.mediaPath + BUTTON_NO_FOCUS
        else:
            self.textureButtonNoFocus = "button-nofocus.png"

        for i in range(self.rowCount):
            self.channelButtons[i] = []

        self.clockMode = ADDON_SETTINGS.getSetting("ClockMode")
        self.toRemove = []

    def onFocus(self, controlid):
        pass

    # set the time labels
    def setTimeLabels(self, thetime):
        self.log("setTimeLabels")
        now = datetime.datetime.fromtimestamp(thetime)
        self._setLabelOnce(
            104, now.strftime("%A, %d %B %Y").lstrip("0").replace(" 0", " ")
        )
        delta = datetime.timedelta(minutes=30)

        for i in range(3):
            if self.clockMode == "0":
                self._setLabelOnce(
                    101 + i, now.strftime("%I:%M %p").lstrip("0").replace(" 0", " ")
                )
            else:
                self._setLabelOnce(101 + i, now.strftime("%H:%M"))

            now = now + delta

        self.log("setTimeLabels return")

    def log(self, msg, level=xbmc.LOGDEBUG):
        log("EPGWindow: " + msg, level)

    def onInit(self):
        self.log("onInit")
        # This EPG window instance is reused for every open, so re-arm the
        # alive flag here (closeEPG clears it). The artwork/tagline/type caches
        # are intentionally left intact across opens to stay warm.
        self._alive = True
        # Playlist durations are memoized per open only (see _durationLookup).
        self._durationCache = {}
        # Control wrappers, skin geometry, last-set labels and channel taglines
        # are cached per open only: Kodi may rebuild the window's controls
        # between opens, and settings may change while the guide is closed.
        self._ctrlCache = {}
        self._geomCache = {}
        self._labelCache = {}
        self._taglineByChan = {}
        self._showEpgLogo = None
        # Grid rows are never carried over from a previous open.
        self._rowSigs = [None] * self.rowCount
        timex, timey, timew, timeh = self._geom(120)
        self.currentTimeBar = xbmcgui.ControlImage(
            timex, timey, timew, timeh, self.mediaPath + TIME_BAR
        )

        self.addControl(self.currentTimeBar)

        try:
            textcolor = int(self._ctrl(100).getLabel(), 16)
            focusedcolor = int(self._ctrl(100).getLabel2(), 16)
            self.textfont = self._ctrl(105).getLabel()

            if textcolor > 0:
                self.textcolor = hex(textcolor)[2:]

            if focusedcolor > 0:
                self.focusedcolor = hex(focusedcolor)[2:]
        except:
            pass

        try:
            if (
                self.setChannelButtons(time.time(), self.MyOverlayWindow.currentChannel)
                == False
            ):
                self.log("Unable to add channel buttons")
                return

            curtime = time.time()
            self.focusIndex = -1
            basex, basey, basew, baseh = self._geom(113)

            # set the button that corresponds to the currently playing show
            for i in range(len(self.channelButtons[2])):
                left, top = self.channelButtons[2][i].getPosition()
                width = self.channelButtons[2][i].getWidth()
                left = left - basex
                starttime = self.shownTime + (left / (basew / 5400.0))
                endtime = starttime + (width / (basew / 5400.0))

                if curtime >= starttime and curtime <= endtime:
                    self.focusIndex = i
                    self.setFocus(self.channelButtons[2][i])
                    self.focusTime = int(time.time())
                    self.focusEndTime = endtime
                    break

            # If nothing was highlighted, just select the first button
            if self.focusIndex == -1:
                self.focusIndex = 0
                self.setFocus(self.channelButtons[2][0])
                left, top = self.channelButtons[2][0].getPosition()
                width = self.channelButtons[2][0].getWidth()
                left = left - basex
                starttime = self.shownTime + (left / (basew / 5400.0))
                endtime = starttime + (width / (basew / 5400.0))
                self.focusTime = int(starttime + 30)
                self.focusEndTime = endtime

            self.focusRow = 2
            self.setShowInfo()
        except:
            self.log("Unknown EPG Initialization Exception", xbmc.LOGERROR)
            self.log(traceback.format_exc(), xbmc.LOGERROR)

            try:
                self.close()
            except:
                self.log("Error closing", xbmc.LOGERROR)

            self.MyOverlayWindow.sleepTimeValue = 1
            self.MyOverlayWindow.startSleepTimer()
            return

        self.log("onInit return")

    # setup all channel buttons for a given time
    def setChannelButtons(self, starttime, curchannel, singlerow=-1):
        self.log("setChannelButtons " + str(starttime) + ", " + str(curchannel))
        self.centerChannel = self.MyOverlayWindow.fixChannel(curchannel)
        # This is done twice to guarantee we go back 2 channels.  If the previous 2 channels
        # aren't valid, then doing a fix on curchannel - 2 may result in going back only
        # a single valid channel.
        curchannel = self.MyOverlayWindow.fixChannel(curchannel - 1, False)
        curchannel = self.MyOverlayWindow.fixChannel(curchannel - 1, False)
        starttime = self.roundToHalfHour(int(starttime))
        self.setTimeLabels(starttime)
        self.shownTime = starttime
        basex, basey, basew, _baseh = self._geom(111)
        # (The last row's control is still looked up first, as before, so a
        # skin missing it fails here exactly as it used to.)
        self._geom(110 + self.rowCount)
        timex, timey, timew, timeh = self._geom(120)
        basecur = curchannel
        self.toRemove.append(self.currentTimeBar)
        # Read once per open rather than on every grid rebuild; the setting
        # cannot change while the guide is up.
        if self._showEpgLogo is None:
            self._showEpgLogo = ADDON.getSetting("ShowEpgLogo")
        EpgLogo = self._showEpgLogo
        myadds = []

        rowChans = []
        for i in range(self.rowCount):
            rowChans.append(basecur)
            basecur = self.MyOverlayWindow.fixChannel(basecur + 1)

        # Row reuse. Scrolling past the top or bottom row redraws the whole
        # grid one channel over, so four of the five rows are rows already on
        # screen, one position up or down. A row whose inputs are exactly what
        # they were when it was drawn (see _rowSignature) is moved to its new
        # row instead of being destroyed and re-created: setButtons is a pure
        # function of those inputs, so the buttons would come out identical --
        # only their y differs, and that is set to the new row's. The tuned
        # channel's row always reads the live player and is always rebuilt,
        # and nothing is reused across opens (signatures reset in onInit) or
        # when nothing is playing (then every row is rebuilt as before, so the
        # not-playing path behaves exactly as it always has).
        oldSigs = self._rowSigs
        newSigs = [None] * self.rowCount
        reuse = {}
        used = set()
        if singlerow == -1:
            for i in range(self.rowCount):
                newSigs[i] = self._rowSignature(starttime, rowChans[i], i)
            if any(sig is not None for sig in oldSigs) and self._getPlayer().isPlaying():
                for i in range(self.rowCount):
                    if newSigs[i] is None:
                        continue
                    for j in range(self.rowCount):
                        if j not in used and oldSigs[j] is not None and oldSigs[j] == newSigs[i]:
                            reuse[i] = j
                            used.add(j)
                            break
        self._rowSigs = [None] * self.rowCount

        if reuse:
            # Rows are re-dealt: reused rows keep their button lists, every
            # other old row is queued for removal, and rows to rebuild start
            # from an empty list (setButtons then has nothing to queue).
            oldRows = self.channelButtons
            self.channelButtons = [[] for _row in range(self.rowCount)]
            for j in range(self.rowCount):
                if j not in used:
                    self.toRemove.extend(oldRows[j])
            for i in reuse:
                self.channelButtons[i] = oldRows[reuse[i]]

        for i in range(self.rowCount):
            if singlerow == -1 or singlerow == i:
                if i in reuse:
                    if reuse[i] != i:
                        rowy = self._geom(111 + i)[1]
                        for button in self.channelButtons[i]:
                            bx, by = button.getPosition()
                            button.setPosition(bx, rowy)
                    self._rowSigs[i] = newSigs[i]
                else:
                    self._rowOk = False
                    self.setButtons(starttime, rowChans[i], i)
                    myadds.extend(self.channelButtons[i])
                    if self._rowOk:
                        self._rowSigs[i] = newSigs[i]

        basecur = curchannel

        for i in range(self.rowCount):
            self._setLabelOnce(301 + i, self.MyOverlayWindow.channels[basecur - 1].name)
            basecur = self.MyOverlayWindow.fixChannel(basecur + 1)

        for i in range(self.rowCount):
            try:
                self._setLabelOnce(311 + i, str(curchannel))
            except:
                pass

            try:
                if EpgLogo == "true":
                    self._setImageOnce(321 + i, self._channelLogoPath(curchannel))
            except:
                pass

            curchannel = self.MyOverlayWindow.fixChannel(curchannel + 1)

        now = time.time()
        if now >= starttime and now < starttime + 5400:
            dif = int((starttime + 5400 - now))
            self.currentTimeBar.setPosition(
                int((basex + basew - (timew / 2)) - (dif * (basew / 5400.0))), timey
            )
        else:
            if now < starttime:
                self.currentTimeBar.setPosition(basex, timey)
            else:
                self.currentTimeBar.setPosition(basex + basew - timew, timey)

        myadds.append(self.currentTimeBar)

        try:
            self.removeControls(self.toRemove)
        except:
            for cntrl in self.toRemove:
                try:
                    self.removeControl(cntrl)
                except:
                    pass

        self.addControls(myadds)
        self.toRemove = []

        # Clean up old cache entries when changing time/channels
        self.cleanupArtworkCache()

        self.log("setChannelButtons return")

    def cleanupArtworkCache(self):
        """Keep the artwork cache bounded. It is a _BoundedCache now, which
        evicts oldest-first as entries are added, so there is nothing left to
        trim here; kept so existing callers need not change."""
        pass

    # round the given time down to the nearest half hour
    def roundToHalfHour(self, thetime):
        n = datetime.datetime.fromtimestamp(thetime)
        delta = datetime.timedelta(minutes=30)

        if n.minute > 29:
            n = n.replace(minute=30, second=0, microsecond=0)
        else:
            n = n.replace(minute=0, second=0, microsecond=0)

        return time.mktime(n.timetuple())

    # round the given time down to the start of its 3-hour clock block
    def floorTo3HourBlock(self, thetime):
        n = datetime.datetime.fromtimestamp(thetime)
        blockHour = (n.hour // 3) * 3
        n = n.replace(hour=blockHour, minute=0, second=0, microsecond=0)
        return time.mktime(n.timetuple())

    def isMusicChannel(self, curchannel):
        """Return True if the given channel is a music channel."""
        try:
            channelName = self.MyOverlayWindow.channels[curchannel - 1].name
        except:
            return False

        if not channelName:
            return False

        channelLower = channelName.lower()

        hasVideoKeyword = any(k in channelLower for k in VIDEO_EXCLUDE_KEYWORDS)

        isMusic = False
        if not hasVideoKeyword:
            isMusic = any(k in channelLower for k in MUSIC_KEYWORDS)
            # Channel type 12 = music genre (cached read, not a settings hit
            # on every keypress).
            if not isMusic and self._channelType(curchannel) == 12:
                isMusic = True

        return isMusic

    def _channelType(self, chan):
        """Channel type as int (or None), cached for the EPG window's life.
        Channel types do not change mid-session, so this avoids a settings read
        on every isMusicChannel()/keypress call."""
        if chan in self.channelTypeCache:
            return self.channelTypeCache[chan]
        try:
            chtype = int(ADDON_SETTINGS.getSetting("Channel_" + str(chan) + "_type"))
        except:
            chtype = None
        self.channelTypeCache[chan] = chtype
        return chtype

    def _getPlayer(self):
        if self._player is None:
            self._player = xbmc.Player()
        return self._player

    def _ctrl(self, cid):
        """getControl(cid), with the wrapper kept for the rest of this open."""
        c = self._ctrlCache.get(cid)
        if c is None:
            c = self.getControl(cid)
            self._ctrlCache[cid] = c
        return c

    def _geom(self, cid):
        """(x, y, width, height) of a skin control, read once per open. These
        are the fixed skin placeholders (row bars 111-115, time bar 120) that
        nothing moves, and were re-read three calls at a time on every row
        build and every keypress."""
        g = self._geomCache.get(cid)
        if g is None:
            c = self._ctrl(cid)
            x, y = c.getPosition()
            g = (x, y, c.getWidth(), c.getHeight())
            self._geomCache[cid] = g
        return g

    def _setLabelOnce(self, cid, text):
        """setLabel, skipped when this open already set exactly that text on
        that control (vertical scrolls keep the time labels, horizontal pages
        keep the channel names/numbers)."""
        key = ("label", cid)
        if key in self._labelCache and self._labelCache[key] == text:
            return
        self._ctrl(cid).setLabel(text)
        self._labelCache[key] = text

    def _setImageOnce(self, cid, path):
        key = ("image", cid)
        if key in self._labelCache and self._labelCache[key] == path:
            return
        self._ctrl(cid).setImage(path)
        self._labelCache[key] = path

    def _rowSignature(self, starttime, chan, row):
        """Everything setButtons(starttime, chan, row) reads, or None when the
        row must always be rebuilt. Two equal signatures mean setButtons would
        draw identical buttons (identical x, width, height, label and style;
        y is the row's own), which is what lets setChannelButtons move a row
        instead of rebuilding it.

        Covered: the time window; the (fixed) channel number and the Channel
        object; its Playlist, size and first/last PlaylistItem identity (any
        load builds new items, any append changes the size -- so titles and
        durations are unchanged); the reference point (playlistPosition,
        showTimeOffset, lastAccessTime); isPaused; name; music detection and
        tagline; the short-item settings; and the target row's x/width/height.
        Colours, font and textures are fixed per open, and signatures are
        reset in onInit. The tuned channel reads the live player instead of
        its stored reference, so it gets no signature and is always rebuilt.
        """
        try:
            ov = self.MyOverlayWindow
            chan = ov.fixChannel(chan)
            if chan == ov.currentChannel:
                return None
            c = ov.channels[chan - 1]
            pl = c.Playlist
            size = pl.size()
            items = pl.itemlist
            first = items[0] if size else None
            last = items[-1] if size else None
            basex, basey, basew, baseh = self._geom(111 + row)
            isMusic = self.isMusicChannel(chan)
            tagline = self.getChannelTagline(chan) if isMusic else None
            return (
                starttime, chan, c, pl, size, first, last,
                c.playlistPosition, c.showTimeOffset, c.lastAccessTime,
                c.isPaused, c.name, isMusic, tagline,
                ov.hideShortItems, ov.shortItemLength,
                basex, basew, baseh,
            )
        except Exception:
            return None

    def _durationLookup(self, chanIndex):
        """A memoized channels[chanIndex].getItemDuration for the walks below.

        Placing a grid row or finding the programme under the cursor walks the
        playlist item by item from the channel's last known reference point,
        which can be a day or more of items away; every step of that called
        getItemDuration -- two to three acquisitions of the Playlist semaphore
        each (fixPlaylistIndex's size() calls plus getduration), several times
        per step, for every row on every rebuild and on every keypress. The
        durations are immutable once a playlist is loaded, so they are read
        once per index and kept.

        Invalidation: the memo is dropped on every EPG open (onInit), and on
        every use it is checked against the channel object, its Playlist, the
        playlist size and the identity of its first and last PlaylistItem. A
        playlist load always builds new PlaylistItem objects and an append
        changes the size, so any reload/append/channel swap by the channel
        thread discards the memo. If the playlist cannot be inspected (e.g. it
        is mid-load) the plain, uncached lookup is returned.
        """
        chan = self.MyOverlayWindow.channels[chanIndex]
        getdur = chan.getItemDuration
        try:
            pl = chan.Playlist
            size = pl.size()
            items = pl.itemlist
            first = items[0] if size else None
            last = items[-1] if size else None
        except Exception:
            return getdur

        entry = self._durationCache.get(chanIndex)
        if (
            entry is None
            or entry[0] is not chan
            or entry[1] is not pl
            or entry[2] != size
            or entry[3] is not first
            or entry[4] is not last
        ):
            memo = {}
            self._durationCache[chanIndex] = (chan, pl, size, first, last, memo)
        else:
            memo = entry[5]
            if len(memo) > 20000:
                memo.clear()

        def dur(index):
            try:
                return memo[index]
            except KeyError:
                d = getdur(index)
                memo[index] = d
                return d

        return dur

    def _channelLogoPath(self, chan):
        """Resolve a channel's EPG logo path, probing the (possibly NFS) logo
        file only once per channel for the window's life. Logos don't change
        mid-session, so this keeps the FileAccess.exists() off the per-keypress
        vertical-scroll path (it ran for all 5 rows on every GoUp/GoDown)."""
        if chan in self.logoPathCache:
            return self.logoPathCache[chan]
        path = IMAGES_LOC + "Default.png"
        try:
            logo = (
                self.channelLogos
                + ascii(self.MyOverlayWindow.channels[chan - 1].name)
                + "_c.png"
            )
            if FileAccess.exists(logo):
                path = logo
        except:
            pass
        self.logoPathCache[chan] = path
        return path

    def getChannelTagline(self, curchannel):
        """Tagline shown on a music channel's EPG blocks; falls back to name.

        Cached per EPG open (cleared in onInit): Globals.ADDON_SETTINGS is a
        linear scan of every stored setting, and this ran for every music row
        on every grid rebuild. The tagline can only change through the channel
        config, never while the guide is open.
        """
        cached = self._taglineByChan.get(curchannel, _MISSING)
        if cached is not _MISSING:
            return cached
        result = self._readChannelTagline(curchannel)
        self._taglineByChan[curchannel] = result
        return result

    def _readChannelTagline(self, curchannel):
        tagline = ""
        try:
            tagline = Globals.ADDON_SETTINGS.getSetting(
                "Channel_" + str(curchannel) + "_tagline"
            )
        except:
            tagline = ""

        if tagline and tagline.strip():
            return tagline.strip()

        try:
            name = self.MyOverlayWindow.channels[curchannel - 1].name
            if name:
                return name
        except:
            pass

        return "Music"

    def musicResolveTime(self, cursorTime):
        """For music blocks: use 'now' when the focused block is live, else its start."""
        blockStart = self.floorTo3HourBlock(cursorTime)
        now = time.time()
        if blockStart <= now < blockStart + 10800:
            return now
        return blockStart

    def buildMusicBlocks(self, starttime, curchannel, row, basex, basey, basew, baseh):
        """Draw a music row as solid 3-hour blocks labeled with the channel tagline."""
        pps = basew / 5400.0
        winStart = starttime
        winEnd = starttime + 5400
        label = clean_display_text(self.getChannelTagline(curchannel))

        cur = self.floorTo3HourBlock(winStart)
        guard = 0
        while cur < winEnd and guard < 100:
            guard += 1
            blockEnd = cur + 10800
            segStart = max(cur, winStart)
            segEnd = min(blockEnd, winEnd)
            width = int((segEnd - segStart) * pps)
            xpos = int(basex + (segStart - winStart) * pps)
            cur = blockEnd

            if width < 30:
                continue
            if xpos + width > basex + basew:
                width = basex + basew - xpos

            self.channelButtons[row].append(
                xbmcgui.ControlButton(
                    xpos,
                    basey,
                    width,
                    baseh,
                    label,
                    focusTexture=self.textureButtonFocus,
                    noFocusTexture=self.textureButtonNoFocus,
                    alignment=4,
                    font=self.textfont,
                    shadowColor="0xAA000000",
                    textColor=self.textcolor,
                    focusedColor=self.focusedcolor,
                )
            )

    # create the buttons for the specified channel in the given row
    def setButtons(self, starttime, curchannel, row):
        try:
            curchannel = self.MyOverlayWindow.fixChannel(curchannel)
            # Compute once per row (constant for the whole call) instead of
            # re-detecting per grid cell in the draw loop below.
            isMusic = self.isMusicChannel(curchannel)
            basex, basey, basew, baseh = self._geom(111 + row)

            if self._getPlayer().isPlaying() == False:
                self.log("No video is playing, not adding buttons")
                self.closeEPG()
                return False

            # Backup all of the buttons to an array
            self.toRemove.extend(self.channelButtons[row])
            del self.channelButtons[row][:]

            # if the channel is paused, then only 1 button needed
            if self.MyOverlayWindow.channels[curchannel - 1].isPaused:
                self.channelButtons[row].append(
                    xbmcgui.ControlButton(
                        basex,
                        basey,
                        basew,
                        baseh,
                        self.MyOverlayWindow.channels[curchannel - 1].getCurrentTitle()
                        + " (paused)",
                        focusTexture=self.textureButtonFocus,
                        noFocusTexture=self.textureButtonNoFocus,
                        alignment=4,
                        font=self.textfont,
                        textColor=self.textcolor,
                        shadowColor="0xAA000000",
                        focusedColor=self.focusedcolor,
                    )
                )
            elif isMusic:
                # Music rows render as solid 3-hour tagline blocks instead of
                # one skinny cell per song (the per-song info still shows on hover)
                self.buildMusicBlocks(
                    starttime, curchannel, row, basex, basey, basew, baseh
                )
            else:
                # Find the show that was running at the given time
                # Use the current time and show offset to calculate it
                # At timedif time, channelShowPosition was playing at channelTimes
                # The only way this isn't true is if the current channel is curchannel since
                # it could have been fast forwarded or rewinded (rewound)?
                # The tuned channel is the one place the stored reference is
                # stale -- it has been playing, and may have been paused or
                # seeked -- so the player is asked instead. It raises the
                # instant nothing is playing, which is every channel change
                # and every stop, and this runs on the way into the guide.
                # Unguarded it ends the script; the stored values are what
                # every other channel uses anyway.
                if curchannel == self.MyOverlayWindow.currentChannel:
                    try:
                        # Channels play from the music playlist (Overlay
                        # loads them there; every other reader uses it). The
                        # video one is empty or a preemption's single file.
                        playlistpos = int(
                            xbmc.PlayList(xbmc.PLAYLIST_MUSIC).getposition())
                        videotime = self._getPlayer().getTime()
                        reftime = time.time()
                    except RuntimeError:
                        playlistpos = self.MyOverlayWindow.channels[
                            curchannel - 1
                        ].playlistPosition
                        videotime = self.MyOverlayWindow.channels[
                            curchannel - 1
                        ].showTimeOffset
                        reftime = self.MyOverlayWindow.channels[
                            curchannel - 1
                        ].lastAccessTime
                else:
                    playlistpos = self.MyOverlayWindow.channels[
                        curchannel - 1
                    ].playlistPosition
                    videotime = self.MyOverlayWindow.channels[
                        curchannel - 1
                    ].showTimeOffset
                    reftime = self.MyOverlayWindow.channels[
                        curchannel - 1
                    ].lastAccessTime

                # normalize reftime to the beginning of the video
                reftime -= videotime

                # Memoized getItemDuration (see _durationLookup).
                dur = self._durationLookup(curchannel - 1)

                while reftime > starttime:
                    playlistpos -= 1
                    # No need to check bounds on the playlistpos, the duration function makes sure it is correct
                    reftime -= dur(playlistpos)

                while reftime + dur(playlistpos) < starttime:
                    reftime += dur(playlistpos)
                    playlistpos += 1

                # create a button for each show that runs in the next hour and a half
                endtime = starttime + 5400
                totaltime = 0
                totalloops = 0

                while reftime < endtime and totalloops < 1000:
                    xpos = int(basex + (totaltime * (basew / 5400.0)))
                    tmpdur = dur(playlistpos)
                    shouldskip = False

                    # this should only happen the first time through this loop
                    # it shows the small portion of the show before the current one
                    if reftime < starttime:
                        tmpdur -= starttime - reftime
                        reftime = starttime

                        if tmpdur < 60 * 3:
                            shouldskip = True

                    # Don't show very short videos
                    if self.MyOverlayWindow.hideShortItems and shouldskip == False:
                        if dur(playlistpos) < self.MyOverlayWindow.shortItemLength:
                            shouldskip = True
                            tmpdur = 0
                        else:
                            nextlen = dur(playlistpos + 1)
                            prevlen = dur(playlistpos - 1)

                            if nextlen < 60:
                                tmpdur += nextlen / 2

                            if prevlen < 60:
                                tmpdur += prevlen / 2

                    width = int((basew / 5400.0) * tmpdur)

                    if width < 30 and shouldskip == False:
                        width = 30
                        tmpdur = int(30.0 / (basew / 5400.0))

                    if width + xpos > basex + basew:
                        width = basex + basew - xpos

                    if shouldskip == False and width >= 30:
                        mylabel = self.MyOverlayWindow.channels[
                            curchannel - 1
                        ].getItemTitle(playlistpos)

                        # On a music channel, show only the song title (strip the
                        # "Artist - " prefix). isMusic was computed once per row.
                        if isMusic and " - " in mylabel:
                            parts = mylabel.split(" - ")
                            if len(parts) >= 2:
                                mylabel = parts[1].strip()

                        self.channelButtons[row].append(
                            xbmcgui.ControlButton(
                                xpos,
                                basey,
                                width,
                                baseh,
                                clean_display_text(mylabel),
                                focusTexture=self.textureButtonFocus,
                                noFocusTexture=self.textureButtonNoFocus,
                                alignment=4,
                                font=self.textfont,
                                shadowColor="0xAA000000",
                                textColor=self.textcolor,
                                focusedColor=self.focusedcolor,
                            )
                        )

                    totaltime += tmpdur
                    reftime += tmpdur
                    playlistpos += 1
                    totalloops += 1

                if totalloops >= 1000:
                    self.log(
                        "Broken big loop, too many loops, reftime is "
                        + str(reftime)
                        + ", endtime is "
                        + str(endtime)
                    )

                # If there were no buttons added, show some default button
                if len(self.channelButtons[row]) == 0:
                    self.channelButtons[row].append(
                        xbmcgui.ControlButton(
                            basex,
                            basey,
                            basew,
                            baseh,
                            clean_display_text(self.MyOverlayWindow.channels[curchannel - 1].name),
                            focusTexture=self.textureButtonFocus,
                            noFocusTexture=self.textureButtonNoFocus,
                            alignment=4,
                            font=self.textfont,
                            textColor=self.textcolor,
                            shadowColor="0xFF000000",
                            focusedColor=self.focusedcolor,
                        )
                    )

            # Reached only when the row was built completely (see
            # setChannelButtons' row reuse).
            self._rowOk = True
        except:
            self.log("Exception in setButtons", xbmc.LOGERROR)
            self.log(traceback.format_exc(), xbmc.LOGERROR)

        return True

    def onAction(self, act):
        self.log("onAction " + str(act.getId()))

        if self.actionSemaphore.acquire(False) == False:
            self.log("Unable to get semaphore")
            return

        action = act.getId()

        try:
            if action in ACTION_PREVIOUS_MENU:
                self.closeEPG()
            elif action == ACTION_MOVE_DOWN:
                self.GoDown()
            elif action == ACTION_MOVE_UP:
                self.GoUp()
            elif action == ACTION_MOVE_LEFT:
                self.GoLeft()
            elif action == ACTION_MOVE_RIGHT:
                self.GoRight()
            elif action == ACTION_STOP:
                self.closeEPG()
            elif action == ACTION_SELECT_ITEM:
                lastaction = time.time() - self.lastActionTime

                if lastaction >= 2:
                    self.selectShow()
                    self.closeEPG()
                    self.lastActionTime = time.time()
        except:
            self.log("Unknown EPG Exception", xbmc.LOGERROR)
            self.log(traceback.format_exc(), xbmc.LOGERROR)

            try:
                self.close()
            except:
                self.log("Error closing", xbmc.LOGERROR)

            self.MyOverlayWindow.sleepTimeValue = 1
            self.MyOverlayWindow.startSleepTimer()
            return

        self.actionSemaphore.release()
        self.log("onAction return")

    def closeEPG(self):
        self.log("closeEPG")

        # Stop any in-flight background info loads from touching controls on a
        # window that is going away.
        self._alive = False
        try:
            if self._slowInfoTimer is not None:
                self._slowInfoTimer.cancel()
        except Exception:
            pass

        try:
            self.removeControl(self.currentTimeBar)
            self.MyOverlayWindow.startSleepTimer()
        except:
            pass

        self.close()

    def onControl(self, control):
        self.log("onControl")

    # Run when a show is selected, so close the epg and run the show
    def onClick(self, controlid):
        self.log("onClick")

        if self.actionSemaphore.acquire(False) == False:
            self.log("Unable to get semaphore")
            return

        lastaction = time.time() - self.lastActionTime

        if lastaction >= 2:
            for i in range(self.rowCount):
                for x in range(len(self.channelButtons[i])):
                    mycontrol = self.channelButtons[i][x]

                    # Match by control id. Comparing the control objects
                    # directly (getControl(controlid) == mycontrol) fails on
                    # Kodi's Python 3, so onClick never found the pressed button
                    # and just closed the EPG without ever calling selectShow -
                    # Enter appeared to do nothing but close.
                    try:
                        buttonId = mycontrol.getId()
                    except:
                        continue

                    if controlid == buttonId:
                        self.focusRow = i
                        self.focusIndex = x
                        self.selectShow()
                        self.closeEPG()
                        self.lastActionTime = time.time()
                        self.actionSemaphore.release()
                        self.log("onClick found button return")
                        return

            self.lastActionTime = time.time()
            self.closeEPG()

        self.actionSemaphore.release()
        self.log("onClick return")

    def GoDown(self):
        self.log("goDown")

        # change controls to display the proper junks
        if self.focusRow == self.rowCount - 1:
            self.setChannelButtons(
                self.shownTime, self.MyOverlayWindow.fixChannel(self.centerChannel + 1)
            )
            self.focusRow = self.rowCount - 2

        self.setProperButton(self.focusRow + 1)
        self.log("goDown return")

    def GoUp(self):
        self.log("goUp")

        # same as godown
        # change controls to display the proper junks
        if self.focusRow == 0:
            self.setChannelButtons(
                self.shownTime,
                self.MyOverlayWindow.fixChannel(self.centerChannel - 1, False),
            )
            self.focusRow = 1

        self.setProperButton(self.focusRow - 1)
        self.log("goUp return")

    def GoLeft(self):
        self.log("goLeft")
        basex, basey, basew, _baseh = self._geom(111 + self.focusRow)

        # change controls to display the proper junks
        if self.focusIndex == 0:
            left, top = self.channelButtons[self.focusRow][
                self.focusIndex
            ].getPosition()
            width = self.channelButtons[self.focusRow][self.focusIndex].getWidth()
            left = left - basex
            starttime = self.shownTime + (left / (basew / 5400.0))
            self.setChannelButtons(self.shownTime - 1800, self.centerChannel)
            curbutidx = self.findButtonAtTime(self.focusRow, starttime + 30)

            if (curbutidx - 1) >= 0:
                self.focusIndex = curbutidx - 1
            else:
                self.focusIndex = 0
        else:
            self.focusIndex -= 1

        left, top = self.channelButtons[self.focusRow][self.focusIndex].getPosition()
        width = self.channelButtons[self.focusRow][self.focusIndex].getWidth()
        left = left - basex
        starttime = self.shownTime + (left / (basew / 5400.0))
        endtime = starttime + (width / (basew / 5400.0))
        self.setFocus(self.channelButtons[self.focusRow][self.focusIndex])
        self.setShowInfo()
        self.focusEndTime = endtime
        self.focusTime = starttime + 30
        self.log("goLeft return")

    def GoRight(self):
        self.log("goRight")
        basex, basey, basew, _baseh = self._geom(111 + self.focusRow)

        # change controls to display the proper junks
        if self.focusIndex == len(self.channelButtons[self.focusRow]) - 1:
            left, top = self.channelButtons[self.focusRow][
                self.focusIndex
            ].getPosition()
            width = self.channelButtons[self.focusRow][self.focusIndex].getWidth()
            left = left - basex
            starttime = self.shownTime + (left / (basew / 5400.0))
            self.setChannelButtons(self.shownTime + 1800, self.centerChannel)
            curbutidx = self.findButtonAtTime(self.focusRow, starttime + 30)

            if (curbutidx + 1) < len(self.channelButtons[self.focusRow]):
                self.focusIndex = curbutidx + 1
            else:
                self.focusIndex = len(self.channelButtons[self.focusRow]) - 1
        else:
            self.focusIndex += 1

        left, top = self.channelButtons[self.focusRow][self.focusIndex].getPosition()
        width = self.channelButtons[self.focusRow][self.focusIndex].getWidth()
        left = left - basex
        starttime = self.shownTime + (left / (basew / 5400.0))
        endtime = starttime + (width / (basew / 5400.0))
        self.setFocus(self.channelButtons[self.focusRow][self.focusIndex])
        self.setShowInfo()
        self.focusEndTime = endtime
        self.focusTime = starttime + 30
        self.log("goRight return")

    def findButtonAtTime(self, row, selectedtime):
        self.log("findButtonAtTime " + str(row))
        basex, basey, basew, baseh = self._geom(111 + row)

        for i in range(len(self.channelButtons[row])):
            left, top = self.channelButtons[row][i].getPosition()
            width = self.channelButtons[row][i].getWidth()
            left = left - basex
            starttime = self.shownTime + (left / (basew / 5400.0))
            endtime = starttime + (width / (basew / 5400.0))

            if selectedtime >= starttime and selectedtime <= endtime:
                return i

        return -1

    # based on the current focus row and index, find the appropriate button in
    # the new row to set focus to
    def setProperButton(self, newrow, resetfocustime=False):
        self.log("setProperButton " + str(newrow))
        self.focusRow = newrow
        basex, basey, basew, baseh = self._geom(111 + newrow)

        for i in range(len(self.channelButtons[newrow])):
            left, top = self.channelButtons[newrow][i].getPosition()
            width = self.channelButtons[newrow][i].getWidth()
            left = left - basex
            starttime = self.shownTime + (left / (basew / 5400.0))
            endtime = starttime + (width / (basew / 5400.0))

            if self.focusTime >= starttime and self.focusTime <= endtime:
                self.focusIndex = i
                self.setFocus(self.channelButtons[newrow][i])
                self.setShowInfo()
                self.focusEndTime = endtime

                if resetfocustime:
                    self.focusTime = starttime + 30

                self.log("setProperButton found button return")
                return

        self.focusIndex = 0
        self.setFocus(self.channelButtons[newrow][0])
        left, top = self.channelButtons[newrow][0].getPosition()
        width = self.channelButtons[newrow][0].getWidth()
        left = left - basex
        starttime = self.shownTime + (left / (basew / 5400.0))
        endtime = starttime + (width / (basew / 5400.0))
        self.focusEndTime = endtime

        if resetfocustime:
            self.focusTime = starttime + 30

        self.setShowInfo()
        self.log("setProperButton return")

    def setShowInfo(self):
        self.log("setShowInfo")
        # Every call represents the user landing on a new cell. Bump the token
        # so any background info load from a previous cell knows it is stale.
        self._infoToken += 1
        token = self._infoToken
        basex, basey, basew, baseh = self._geom(111 + self.focusRow)
        # use the selected time to set the video
        left, top = self.channelButtons[self.focusRow][self.focusIndex].getPosition()
        width = self.channelButtons[self.focusRow][self.focusIndex].getWidth()
        left = left - basex + (width / 2)
        starttime = self.shownTime + (left / (basew / 5400.0))
        chnoffset = self.focusRow - 2
        newchan = self.centerChannel

        while chnoffset != 0:
            if chnoffset > 0:
                newchan = self.MyOverlayWindow.fixChannel(newchan + 1, True)
                chnoffset -= 1
            else:
                newchan = self.MyOverlayWindow.fixChannel(newchan - 1, False)
                chnoffset += 1

        # Music blocks span 3 hours: resolve to the live song for the current
        # block, otherwise the song at the block's start time.
        if self.isMusicChannel(newchan):
            starttime = self.musicResolveTime(starttime)

        plpos = self.determinePlaylistPosAtTime(starttime, newchan)

        if plpos == -1:
            self.log("Unable to find the proper playlist to set from EPG")
            return

        # Get the title
        title = self.MyOverlayWindow.channels[newchan - 1].getItemTitle(plpos)
        self._ctrl(500).setLabel(clean_display_text(title))

        # Music-channel detection -- shared logic, with the channel-type read
        # cached (no per-keypress settings hit, no keyword-list reallocation).
        channelName = self.MyOverlayWindow.channels[newchan - 1].name
        isMusicChannel = self.isMusicChannel(newchan)

        # The item's file is read once here (an in-memory playlist lookup) and
        # is both the music branch's filename and part of every slow-info
        # cache key, so a cached tagline/plot/artwork is only ever served for
        # the very same programme it was loaded for.
        itemPath = self.MyOverlayWindow.channels[newchan - 1].getItemFilename(plpos)
        cacheKey = (newchan - 1, plpos, itemPath)

        # Slow NFS work (movie tagline, artwork) is resolved from cache below
        # when possible, or loaded on a background thread when not. These flags
        # record what still needs loading after the fast in-memory labels are
        # set.
        needTagline = False
        needArtwork = False
        needMusicPlot = False

        if isMusicChannel:  # Music channels
            # Try to parse artist from the filename
            filename = itemPath

            if filename:
                # Extract just the filename without path
                filename = os.path.basename(filename)

                # Remove file extension
                filename = os.path.splitext(filename)[0]

                # Parse the filename pattern: Artist - Song - Album - Genre - Year - Format - Bitrate
                parts = filename.split(" - ")

                if len(parts) >= 2:
                    artist = parts[0].strip()
                    song = parts[1].strip()

                    # Set the second line to artist
                    self._ctrl(501).setLabel(clean_display_text(artist))

                    # Build description from available parts
                    desc_parts = []
                    if len(parts) > 2 and parts[2].strip():
                        desc_parts.append("Album: " + parts[2].strip())
                    if len(parts) > 3 and parts[3].strip():
                        desc_parts.append("Genre: " + parts[3].strip())
                    if len(parts) > 4 and parts[4].strip():
                        desc_parts.append("Year: " + parts[4].strip())

                    description = " | ".join(desc_parts) if desc_parts else "Music"
                    self._ctrl(502).setText(clean_display_text(description))
                else:
                    # Fallback if pattern doesn't match - try parsing from title
                    artist = ""
                    if title and " - " in title:
                        parts = title.split(" - ", 1)
                        if len(parts[0]) < 50:  # Artist names are usually shorter
                            artist = parts[0].strip()

                    if artist:
                        self._ctrl(501).setLabel(clean_display_text(artist))
                    else:
                        # Show cleaned channel name
                        displayName = channelName
                        for prefix in ["Music Genre - ", "Music - ", "Genre - "]:
                            if displayName.startswith(prefix):
                                displayName = displayName[len(prefix) :]
                                break
                        self._ctrl(501).setLabel(clean_display_text(displayName))

                    self._ctrl(502).setText("Music Channel")
            else:
                # No filename available, use title parsing
                artist = ""
                if title and " - " in title:
                    parts = title.split(" - ", 1)
                    if len(parts[0]) < 50:
                        artist = parts[0].strip()

                if artist:
                    self._ctrl(501).setLabel(clean_display_text(artist))
                else:
                    displayName = channelName
                    for prefix in ["Music Genre - ", "Music - ", "Genre - "]:
                        if displayName.startswith(prefix):
                            displayName = displayName[len(prefix) :]
                            break
                    self._ctrl(501).setLabel(clean_display_text(displayName))

                self._ctrl(502).setText("Music Channel")
        else:
            # For video channels
            episodeTitle = self.MyOverlayWindow.channels[
                newchan - 1
            ].getItemEpisodeTitle(plpos)

            # Check if this is a movie (no episode title means it's likely a movie)
            if not episodeTitle or episodeTitle.strip() == "":
                # Likely a movie. The tagline comes from an NFO read over NFS,
                # so serve it from cache for an instant label; otherwise show
                # "Movie" now and fetch the tagline in the background.
                cachedTag = self.taglineCache.get(cacheKey, _MISSING)
                if cachedTag is not _MISSING:
                    self._ctrl(501).setLabel(clean_display_text(cachedTag if cachedTag else "Movie"))
                else:
                    self._ctrl(501).setLabel("Movie")
                    needTagline = True
            else:
                # TV show - episode title is already in memory, set it now
                self._ctrl(501).setLabel(clean_display_text(episodeTitle))

            self._ctrl(502).setText(
                clean_display_text(self.MyOverlayWindow.channels[newchan - 1].getItemDescription(plpos))
            )

        # Audio dramas may carry a <plot> in a per-track NFO. Prefer it for the
        # description line -- served from cache for an instant set, otherwise
        # read in the background like the movie tagline so the keypress never
        # blocks on the file read.
        if isMusicChannel:
            cachedPlot = self.musicPlotCache.get(cacheKey, _MISSING)
            if cachedPlot is not _MISSING:
                if cachedPlot:
                    self._ctrl(502).setText(clean_display_text(cachedPlot))
            else:
                needMusicPlot = True

        # Artwork: an instant set from cache; otherwise show the local default
        # immediately and resolve the real (possibly NFS) artwork in the
        # background so navigation never blocks on it.
        showArtwork = self.artworkCache.get(cacheKey, _MISSING)
        if showArtwork is not _MISSING:
            self._ctrl(503).setImage(to_kodi_str(showArtwork))
        else:
            self._ctrl(503).setImage(to_kodi_str(IMAGES_LOC + "Default.png"))
            needArtwork = True

        # Push the slow NFS work (if any) off the keypress path, debounced so a
        # fast scroll does not fire a network load for every cell it passes
        # over. Each keypress cancels the previous pending load and schedules a
        # new one; only the cell the user settles on actually loads. The timer
        # fires on its own thread, so the load still runs off the UI thread and
        # the action semaphore is released immediately (keys are never dropped).
        if needTagline or needArtwork or needMusicPlot:
            try:
                if self._slowInfoTimer is not None:
                    self._slowInfoTimer.cancel()
                self._slowInfoTimer = threading.Timer(
                    self.slowInfoDebounce,
                    self._loadSlowInfo,
                    args=(token, newchan, plpos, needTagline, needArtwork, needMusicPlot, itemPath),
                )
                self._slowInfoTimer.name = "EPGSlowInfo"
                self._slowInfoTimer.daemon = True
                self._slowInfoTimer.start()
            except Exception as e:
                # If the timer cannot be scheduled, load inline so the panel is
                # never left showing the placeholders.
                self.log("EPG slow-info timer failed, loading inline: " + str(e), xbmc.LOGERROR)
                self._loadSlowInfo(token, newchan, plpos, needTagline, needArtwork, needMusicPlot, itemPath)

        self.log("setShowInfo return")

    def _loadSlowInfo(self, token, newchan, plpos, needTagline, needArtwork, needMusicPlot=False,
                      itemPath=_MISSING):
        """Resolve tagline/artwork/audio-plot off the UI thread and apply if still current.

        Runs on a background thread spawned by setShowInfo. All NFS access (the
        NFO tagline/plot reads and the artwork existence probes) happens here
        instead of on the keypress path. The result is applied only if the EPG
        is still open and the user has not moved to another cell since (token
        check), so a late result can never overwrite the wrong cell.
        """
        try:
            if itemPath is _MISSING:
                itemPath = self.MyOverlayWindow.channels[newchan - 1].getItemFilename(plpos)
            cacheKey = (newchan - 1, plpos, itemPath)

            # The caches bound themselves (oldest-first) as entries are added.
            tagline = None
            if needTagline:
                tagline = self.getMovieTagline(itemPath) if itemPath else None
                self.taglineCache[cacheKey] = tagline if tagline else ""

            musicPlot = None
            if needMusicPlot:
                musicPlot = self._readNfoPlot(itemPath) if itemPath else ""
                self.musicPlotCache[cacheKey] = musicPlot if musicPlot else ""

            showArtwork = None
            if needArtwork:
                # getShowArtwork populates self.artworkCache itself.
                showArtwork = self.getShowArtwork(newchan - 1, plpos, itemPath)

            # Apply only if this is still the focused cell and the window is open.
            if not self._alive or token != self._infoToken:
                return

            if needTagline:
                try:
                    self.getControl(501).setLabel(clean_display_text(tagline if tagline else "Movie"))
                except Exception:
                    pass
            if needMusicPlot and musicPlot:
                try:
                    self.getControl(502).setText(clean_display_text(musicPlot))
                except Exception:
                    pass
            if needArtwork and showArtwork:
                try:
                    self.getControl(503).setImage(to_kodi_str(showArtwork))
                except Exception:
                    pass
        except Exception as e:
            self.log("Error in _loadSlowInfo: " + str(e), xbmc.LOGERROR)

    def _readNfoPlot(self, itemPath):
        """Read <plot> from an item's sidecar NFO (same base name) for audio dramas.

        Mirrors the recommendations reader in Overlay: the tracks carry a
        per-file NFO (<episodedetails> with a <plot>) like movies do. Returns
        the plot text, or "" if there is no readable NFO/plot.
        """
        try:
            if not itemPath:
                return ""
            nfoPath = os.path.splitext(itemPath)[0] + ".nfo"
            if not FileAccess.exists(nfoPath):
                return ""
            nfoFile = FileAccess.open(nfoPath, "r")
            try:
                content = nfoFile.read(1024 * 1024)
            finally:
                nfoFile.close()
            if not content:
                return ""
            root = ET.fromstring(content)
            node = root.find(".//plot")
            if node is None or not node.text:
                node = root.find(".//outline")
            if node is not None and node.text:
                return node.text.strip()
        except Exception as e:
            self.log("Error reading NFO plot for %s: %s" % (itemPath, str(e)), xbmc.LOGERROR)
        return ""

    def getShowArtwork(self, channelIndex, playlistPosition, itemPath=_MISSING):
        """Get artwork for the show/movie at the specified position with caching"""
        # The item's file is part of the cache key (see artworkCache in
        # __init__), so it is looked up before the cache check. A failure here
        # is re-raised inside the try below, where the original lookup lived,
        # so it is still reported the same way.
        pathError = None
        if itemPath is _MISSING:
            try:
                itemPath = self.MyOverlayWindow.channels[channelIndex].getItemFilename(
                    playlistPosition
                )
            except Exception as e:
                itemPath = None
                pathError = e

        cache_key = (channelIndex, playlistPosition, itemPath)

        # Check cache first
        cached = self.artworkCache.get(cache_key, _MISSING)
        if cached is not _MISSING:
            self.log(
                "Using cached artwork for channel "
                + str(channelIndex + 1)
                + ", position "
                + str(playlistPosition)
            )
            return cached

        self.log(
            "getShowArtwork channel: "
            + str(channelIndex + 1)
            + ", position: "
            + str(playlistPosition)
        )

        showArtwork = None
        # True when showArtwork is a folder file FileAccess.exists() has just
        # confirmed, so the fallback check below need not probe it again.
        artVerified = False

        try:
            # The file path for the current item was looked up above.
            if pathError is not None:
                raise pathError

            if itemPath and FileAccess.exists(itemPath):
                # Extract the directory path
                itemDir = os.path.dirname(itemPath)

                # For TV shows, check if we're in a season folder and go up one level
                dirName = os.path.basename(itemDir).lower()
                if (
                    dirName.startswith("season")
                    or dirName.startswith("s0")
                    or dirName.startswith("s1")
                ):
                    itemDir = os.path.dirname(itemDir)

                # List of possible artwork filenames in order of preference
                artworkNames = [
                    "landscape.jpg",
                    "landscape.png",
                    "fanart.jpg",
                    "fanart.png",
                    "backdrop.jpg",
                    "backdrop.png",
                    "background.jpg",
                    "background.png",
                    "art.jpg",
                    "art.png",
                ]

                # Check each possible artwork file
                for artName in artworkNames:
                    artFile = os.path.join(itemDir, artName)
                    if FileAccess.exists(artFile):
                        showArtwork = artFile
                        artVerified = True
                        self.log("Found artwork: " + artFile)
                        break

                # If no artwork found in show folder, try to get from Kodi's cache.
                # Kodi's music playlist holds only the tuned channel's items, so
                # position N in it is this cell's item only on that channel; on
                # any other it is an unrelated show, whose art was shown here.
                if (
                    not showArtwork
                    and channelIndex == self.MyOverlayWindow.currentChannel - 1
                ):
                    try:
                        # Try to get artwork from the playlist item metadata
                        item = xbmc.PlayList(xbmc.PLAYLIST_MUSIC).getitem(
                            playlistPosition
                        )
                        if item:
                            # Try different artwork types
                            for artType in ["landscape", "fanart", "thumb", "poster"]:
                                art = item.getArt(artType)
                                if art:
                                    showArtwork = art
                                    self.log("Found artwork from metadata: " + artType)
                                    break
                    except:
                        pass

        except Exception as e:
            self.log("Error getting show artwork: " + str(e), xbmc.LOGERROR)

        # Fall back to channel logo if no show artwork found. Folder artwork
        # found above was probed a moment ago; probing it again was a second
        # NFS round trip for the same answer on every newly visited cell.
        # Artwork from the playlist item's metadata is still checked.
        if not showArtwork or (not artVerified and not FileAccess.exists(showArtwork)):
            showArtwork = (
                self.channelLogos
                + ascii(self.MyOverlayWindow.channels[channelIndex].name)
                + ".png"
            )
            if not FileAccess.exists(showArtwork):
                showArtwork = IMAGES_LOC + "Default.png"
            self.log("Falling back to channel logo or default")

        # Cache the result
        self.artworkCache[cache_key] = showArtwork

        return showArtwork

    def getMovieTagline(self, itemPath):
        """Get tagline from movie NFO file"""
        self.log("getMovieTagline: " + itemPath)

        try:
            # Get the directory and base filename
            itemDir = os.path.dirname(itemPath)
            itemBase = os.path.basename(itemPath)
            itemName = os.path.splitext(itemBase)[0]

            # Try different NFO filename patterns
            nfoPatterns = [
                os.path.join(itemDir, itemName + ".nfo"),  # Same name as video file
                os.path.join(itemDir, "movie.nfo"),  # Generic movie.nfo
            ]

            for nfoPath in nfoPatterns:
                if FileAccess.exists(nfoPath):
                    self.log("Found NFO file: " + nfoPath)

                    try:
                        # Read the NFO file
                        nfoFile = FileAccess.open(nfoPath, "r")
                        # Read the entire file - FileAccess.read() needs a size parameter
                        # Use a large size to read the whole file
                        nfoContent = nfoFile.read(1024 * 1024)  # Read up to 1MB
                        nfoFile.close()

                        # Parse XML
                        root = ET.fromstring(nfoContent)

                        # Look for tagline in different possible tags
                        tagline = None

                        # Check for 'tagline' tag first (preferred)
                        taglineTag = root.find("tagline")
                        if taglineTag is not None and taglineTag.text:
                            tagline = taglineTag.text.strip()
                            self.log("Found tagline in tagline tag: " + tagline)
                            return tagline

                        # Check for 'outline' tag as fallback
                        outline = root.find("outline")
                        if outline is not None and outline.text:
                            tagline = outline.text.strip()
                            # Truncate long outlines to fit on one line
                            if len(tagline) > 100:
                                tagline = tagline[:97] + "..."
                            self.log("Found tagline in outline tag: " + tagline)
                            return tagline

                    except Exception as e:
                        self.log(
                            "Error parsing NFO file " + nfoPath + ": " + str(e),
                            xbmc.LOGERROR,
                        )
                else:
                    self.log("NFO file not found: " + nfoPath)

        except Exception as e:
            self.log("Error getting movie tagline: " + str(e), xbmc.LOGERROR)

        self.log("No tagline found, returning None")
        return None

    # using the currently selected button, play the proper shows
    def selectShow(self):
        self.log("selectShow")
        basex, basey, basew, baseh = self._geom(111 + self.focusRow)
        # use the selected time to set the video
        left, top = self.channelButtons[self.focusRow][self.focusIndex].getPosition()
        width = self.channelButtons[self.focusRow][self.focusIndex].getWidth()
        left = left - basex + (width / 2)
        starttime = self.shownTime + (left / (basew / 5400.0))

        # Calculate which channel was selected
        chnoffset = self.focusRow - 2
        newchan = self.centerChannel

        while chnoffset != 0:
            if chnoffset > 0:
                newchan = self.MyOverlayWindow.fixChannel(newchan + 1, True)
                chnoffset -= 1
            else:
                newchan = self.MyOverlayWindow.fixChannel(newchan - 1, False)
                chnoffset += 1

        # Music blocks span 3 hours: resolve to the live song for the current
        # block, otherwise the song at the block's start time.
        if self.isMusicChannel(newchan):
            starttime = self.musicResolveTime(starttime)

        plpos = self.determinePlaylistPosAtTime(starttime, newchan)

        if plpos == -1:
            self.log(
                "Unable to find the proper playlist to set from EPG", xbmc.LOGERROR
            )
            return

        # Get the program title for notification purposes
        programTitle = self.MyOverlayWindow.channels[newchan - 1].getItemTitle(plpos)

        # Calculate the end time of the selected program
        # Using the button's left position (before adjustment) to get accurate start/end times
        buttonLeft, _ = self.channelButtons[self.focusRow][self.focusIndex].getPosition()
        buttonWidth = self.channelButtons[self.focusRow][self.focusIndex].getWidth()
        programStartTime = self.shownTime + ((buttonLeft - basex) / (basew / 5400.0))
        programEndTime = self.shownTime + ((buttonLeft - basex + buttonWidth) / (basew / 5400.0))

        # Check if the selected program is currently playing (live TV restriction)
        currentTime = time.time()
        if not (currentTime >= programStartTime and currentTime <= programEndTime):
            self.log("selectShow: Program not currently playing - selection blocked")
            # Get the program's landscape artwork (same as shown in EPG)
            programArtwork = self.getShowArtwork(newchan - 1, plpos)
            # Fall back to Paragon TV icon if no artwork found
            if not programArtwork:
                programArtwork = os.path.join(ADDON_SETTINGS.getAddonInfo('path'), 'icon.png')
            # Format the start time for display
            startDateTime = datetime.datetime.fromtimestamp(programStartTime)
            startTimeStr = startDateTime.strftime('%I:%M %p').lstrip('0')  # e.g., "3:45 PM"
            # Dialog().notification takes the text as an argument; the
            # Notification() builtin parsed it out of one comma-split string,
            # so a title with a comma cut the message short and pushed the
            # rest into the display-time and icon slots.
            xbmcgui.Dialog().notification(
                "Paragon TV",
                "Tune in at %s for %s" % (startTimeStr, programTitle),
                programArtwork,
                7000,
            )
            return

        timedif = (
            time.time() - self.MyOverlayWindow.channels[newchan - 1].lastAccessTime
        )
        pos = self.MyOverlayWindow.channels[newchan - 1].playlistPosition
        showoffset = self.MyOverlayWindow.channels[newchan - 1].showTimeOffset

        # adjust the show and time offsets to properly position inside the playlist
        while showoffset + timedif > self.MyOverlayWindow.channels[
            newchan - 1
        ].getItemDuration(pos):
            timedif -= (
                self.MyOverlayWindow.channels[newchan - 1].getItemDuration(pos)
                - showoffset
            )
            pos = self.MyOverlayWindow.channels[newchan - 1].fixPlaylistIndex(pos + 1)
            showoffset = 0

        if self.MyOverlayWindow.currentChannel == newchan:
            if plpos == xbmc.PlayList(xbmc.PLAYLIST_MUSIC).getposition():
                self.log("selectShow return current show")
                return

        if pos != plpos:
            self.MyOverlayWindow.channels[newchan - 1].setShowPosition(plpos)
            self.MyOverlayWindow.channels[newchan - 1].setShowTime(0)
            self.MyOverlayWindow.channels[newchan - 1].setAccessTime(time.time())

        self.MyOverlayWindow.newChannel = newchan
        self.log("selectShow return")

    def determinePlaylistPosAtTime(self, starttime, channel):
        self.log("determinePlaylistPosAtTime " + str(starttime) + ", " + str(channel))
        channel = self.MyOverlayWindow.fixChannel(channel)

        # if the channel is paused, then it's just the current item
        if self.MyOverlayWindow.channels[channel - 1].isPaused:
            self.log("determinePlaylistPosAtTime paused return")
            return self.MyOverlayWindow.channels[channel - 1].playlistPosition
        else:
            # Find the show that was running at the given time
            # Use the current time and show offset to calculate it
            # At timedif time, channelShowPosition was playing at channelTimes
            # The only way this isn't true is if the current channel is curchannel since
            # it could have been fast forwarded or rewinded (rewound)?
            # See the note on the same call earlier in this file: asking the
            # player raises the instant nothing is playing, and unguarded that
            # ends the script rather than the guide simply being a moment out
            # of date.
            if channel == self.MyOverlayWindow.currentChannel:
                try:
                    playlistpos = xbmc.PlayList(
                        xbmc.PLAYLIST_MUSIC).getposition()
                    videotime = self._getPlayer().getTime()
                    reftime = time.time()
                except RuntimeError:
                    playlistpos = self.MyOverlayWindow.channels[
                        channel - 1
                    ].playlistPosition
                    videotime = self.MyOverlayWindow.channels[
                        channel - 1
                    ].showTimeOffset
                    reftime = self.MyOverlayWindow.channels[
                        channel - 1
                    ].lastAccessTime
            else:
                playlistpos = self.MyOverlayWindow.channels[
                    channel - 1
                ].playlistPosition
                videotime = self.MyOverlayWindow.channels[channel - 1].showTimeOffset
                reftime = self.MyOverlayWindow.channels[channel - 1].lastAccessTime

            # normalize reftime to the beginning of the video
            reftime -= videotime

            # Memoized getItemDuration (see _durationLookup).
            dur = self._durationLookup(channel - 1)

            while reftime > starttime:
                playlistpos -= 1
                reftime -= dur(playlistpos)

            while reftime + dur(playlistpos) < starttime:
                reftime += dur(playlistpos)
                playlistpos += 1

            # Wrapped once and reused: fixPlaylistIndex walks the index back
            # into range one playlist-length (and one semaphore) at a time,
            # and this used to run it twice, once just for the log line.
            playlistpos = self.MyOverlayWindow.channels[channel - 1].fixPlaylistIndex(
                playlistpos
            )
            self.log("determinePlaylistPosAtTime return" + str(playlistpos))
            return playlistpos
