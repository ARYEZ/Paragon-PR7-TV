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

import threading
import time
import traceback

import xbmc
from FileAccess import FileAccess
from Globals import ascii, uni


class PlaylistItem:
    def __init__(self):
        self.duration = 0
        self.filename = ""
        self.description = ""
        self.title = ""
        self.episodetitle = ""


# Exact integer index types (bool deliberately excluded: the wrap loops hand a
# bool back unchanged, while % would turn it into an int).
try:
    _INT_TYPES = (int, long)
except NameError:  # Python 3
    _INT_TYPES = (int,)


class Playlist:
    def __init__(self):
        self.itemlist = []
        self.totalDuration = 0
        # Guards itemlist against a load() running on the channel-list thread
        # while the overlay / EPG read it. A plain Lock gives exactly the
        # mutual exclusion the BoundedSemaphore(1) it replaces did (binary,
        # non-reentrant, every acquire paired with one release), but its
        # acquire/release are C calls -- the semaphore's were several Python
        # frames each, paid on every accessor call the UI makes.
        self.processingSemaphore = threading.Lock()

    def getduration(self, index):
        with self.processingSemaphore:
            if index >= 0 and index < len(self.itemlist):
                return self.itemlist[index].duration

        return 0

    def size(self):
        with self.processingSemaphore:
            return len(self.itemlist)

    def getfilename(self, index):
        with self.processingSemaphore:
            if index >= 0 and index < len(self.itemlist):
                return self.itemlist[index].filename

        return ""

    def getdescription(self, index):
        with self.processingSemaphore:
            if index >= 0 and index < len(self.itemlist):
                return self.itemlist[index].description

        return ""

    def getepisodetitle(self, index):
        with self.processingSemaphore:
            if index >= 0 and index < len(self.itemlist):
                epit = self.itemlist[index].episodetitle
                if ". " in epit:
                    param, epit = epit.split(". ", 1)
                return epit

        return ""

    def getTitle(self, index):
        with self.processingSemaphore:
            if index >= 0 and index < len(self.itemlist):
                return self.itemlist[index].title

        return ""

    def getWrappedItem(self, index):
        """The item at an integer index wrapped into range, in one lock hold.

        Channel.getItem*() used to wrap the index (Channel.fixPlaylistIndex,
        one size() lock round-trip per comparison) and then fetch the field
        (another). For an int or long the wrap loops land on exactly
        index % size, so this does both under a single acquisition -- and,
        being atomic, can no longer pair a size from one load() with an item
        from the next. None when the playlist is empty (the accessors then
        return their empty default, as before). PlaylistItems are never
        mutated once load() has appended them, so reading the returned
        item's fields after the lock is released is safe.
        """
        with self.processingSemaphore:
            size = len(self.itemlist)

            if size == 0:
                return None

            return self.itemlist[index % size]

    def getItemsSnapshot(self):
        """A consistent copy of the item list taken under one lock hold.

        For callers that walk the whole playlist: one acquisition instead of
        several per item, and never a mix of two loads.
        """
        with self.processingSemaphore:
            return list(self.itemlist)

    def getDurations(self):
        """Every item's duration, in order, under one lock hold."""
        with self.processingSemaphore:
            return [item.duration for item in self.itemlist]

    def clear(self):
        del self.itemlist[:]
        self.totalDuration = 0

    def log(self, msg, level=xbmc.LOGDEBUG):
        xbmc.log("script.paragontv-Playlist: " + ascii(msg), level)

    def load(self, filename):
        self.log("load " + filename)
        self.processingSemaphore.acquire()

        # Release the lock however loading ends. It used to be released only
        # on the expected paths, so anything that raised in between -- a
        # failed read, or a corrupt "#EXTINF:abc," duration -- left this
        # playlist locked for good, and the next UI read of the channel
        # blocked forever. Return values and exceptions are unchanged.
        try:
            return self._loadLocked(filename)
        finally:
            self.processingSemaphore.release()

    def _loadLocked(self, filename):
        """load()'s body; runs with processingSemaphore held."""
        self.clear()

        try:
            fle = FileAccess.open(filename, "r")
        except IOError:
            self.log("Unable to open the file: " + filename)
            return False

        # find and read the header
        try:
            lines = fle.readlines()
        except:
            self.log("ERROR loading playlist: " + filename)
            self.log(traceback.format_exc(), xbmc.LOGERROR)

        fle.close()
        realindex = -1

        for i in range(len(lines)):
            if lines[i].startswith("#EXTM3U"):
                realindex = i
                break

        if realindex == -1:
            self.log("Unable to find playlist header for the file: " + filename)
            return False

        # past the header, so get the info
        for i in range(len(lines)):
            # Yield to the other threads every 16 entries rather than on
            # every one: each sleep(0) is a syscall plus a GIL hand-off, and
            # a 16384-entry playlist paid that 16k times per load.
            if not i & 15:
                time.sleep(0)

            if realindex + 1 >= len(lines):
                break

            if len(self.itemlist) > 16384:
                break

            try:
                line = uni(lines[realindex].rstrip())
            except:
                self.log("ERROR: Invalid line in playlist - " + filename)
                self.log(traceback.format_exc(), xbmc.LOGERROR)
                # Skip it. Falling through reused the previous line, which
                # after an item is that item's #EXTINF: it was read again with
                # the next line as its file -- a phantom copy of the item.
                realindex += 1
                continue

            if line[:8] == "#EXTINF:":
                tmpitem = PlaylistItem()
                index = line.find(",")

                if index > 0:
                    # int(float()) tolerates both integer and float duration
                    # strings - existing playlist files written before the
                    # MKVParser int() fix may contain values like "1336.865".
                    tmpitem.duration = int(float(line[8:index]))
                    tmpitem.title = line[index + 1 :]
                    index = tmpitem.title.find("//")

                    if index >= 0:
                        tmpitem.episodetitle = tmpitem.title[index + 2 :]
                        tmpitem.title = tmpitem.title[:index]
                        index = tmpitem.episodetitle.find("//")

                        if index >= 0:
                            tmpitem.description = tmpitem.episodetitle[index + 2 :]
                            tmpitem.episodetitle = tmpitem.episodetitle[:index]

                realindex += 1
                tmpitem.filename = uni(lines[realindex].rstrip())
                self.itemlist.append(tmpitem)
                self.totalDuration += tmpitem.duration

            realindex += 1

        if len(self.itemlist) == 0:
            return False

        return True

    def save(self, filename):
        self.log("save " + filename)
        try:
            fle = FileAccess.open(filename, "w")
        except:
            self.log("save Unable to open the smart playlist", xbmc.LOGERROR)
            return

        flewrite = uni("#EXTM3U\n")

        for i in range(self.size()):
            tmpstr = str(self.getduration(i)) + ","
            tmpstr += (
                self.getTitle(i)
                + "//"
                + self.getepisodetitle(i)
                + "//"
                + self.getdescription(i)
            )
            tmpstr = tmpstr[:2036]
            tmpstr = tmpstr.replace("\\n", " ").replace("\\r", " ").replace('\\"', '"')
            tmpstr = tmpstr + "\n" + self.getfilename(i)
            flewrite += "#EXTINF:" + tmpstr + "\n"

        fle.write(flewrite)
        fle.close()
