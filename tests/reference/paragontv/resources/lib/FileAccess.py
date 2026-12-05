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

import codecs
import os
import random
import shutil
import threading
import time

import Globals
import xbmc
import xbmcvfs

VFS_AVAILABLE = True


FILE_LOCK_MAX_FILE_TIMEOUT = 13
FILE_LOCK_NAME = "FileLock.dat"


class FileAccess:
    @staticmethod
    def log(msg, level=xbmc.LOGDEBUG):
        Globals.log("FileAccess: " + msg, level)

    @staticmethod
    def open(filename, mode, encoding="utf-8"):
        fle = 0
        FileAccess.log("trying to open " + filename)

        try:
            return VFSFile(filename, mode)
        except UnicodeDecodeError:
            # Retry once with the name stripped to ASCII. This called a bare
            # ascii(), which FileAccess never imported: a NameError on Krypton
            # (and on Python 3 the builtin, which quotes the string).
            return VFSFile(Globals.ascii(filename), mode)

        return fle

    @staticmethod
    def copy(orgfilename, newfilename):
        FileAccess.log("copying " + orgfilename + " to " + newfilename)
        xbmcvfs.copy(orgfilename, newfilename)
        return True

    @staticmethod
    def exists(filename):
        try:
            return xbmcvfs.exists(filename)
        except UnicodeDecodeError:
            # Retry once with the name stripped to ASCII (see open above).
            return xbmcvfs.exists(Globals.ascii(filename))

        return False

    @staticmethod
    def openSMB(filename, mode, encoding="utf-8"):
        fle = 0

        if os.name.lower() == "nt":
            newname = "\\\\" + filename[6:]

            try:
                fle = codecs.open(newname, mode, encoding)
            except:
                fle = 0

        return fle

    @staticmethod
    def existsSMB(filename):
        if os.name.lower() == "nt":
            filename = "\\\\" + filename[6:]
            return FileAccess.exists(filename)

        return False

    @staticmethod
    def rename(path, newpath):
        FileAccess.log("rename " + path + " to " + newpath)

        try:
            if xbmcvfs.rename(path, newpath):
                return True
        except:
            pass

        if path[0:6].lower() == "smb://" or newpath[0:6].lower() == "smb://":
            if os.name.lower() == "nt":
                FileAccess.log("Modifying name")
                if path[0:6].lower() == "smb://":
                    path = "\\\\" + path[6:]

                if newpath[0:6].lower() == "smb://":
                    newpath = "\\\\" + newpath[6:]

        try:
            os.rename(path, newpath)
            FileAccess.log("os.rename")
            return True
        except:
            pass

        try:
            shutil.move(path, newpath)
            FileAccess.log("shutil.move")
            return True
        except:
            pass

        FileAccess.log("OSError")
        raise OSError()

    @staticmethod
    def makedirs(directory):
        try:
            os.makedirs(directory)
        except:
            FileAccess._makedirs(directory)

    @staticmethod
    def _makedirs(path):
        if len(path) == 0:
            return False

        if xbmcvfs.exists(path):
            return True

        success = xbmcvfs.mkdir(path)

        if success == False:
            if path == os.path.dirname(path):
                return False

            if FileAccess._makedirs(os.path.dirname(path)):
                return xbmcvfs.mkdir(path)

        return xbmcvfs.exists(path)


class VFSFile:
    def __init__(self, filename, mode):
        Globals.log("VFSFile: trying to open " + filename)

        # Track binary mode ("rb"): on Python 3 xbmcvfs.File.read() returns a
        # decoded str, but binary callers (the A/V duration parsers) need raw
        # bytes for struct.unpack, so those must use readBytes() instead.
        self.binary = "b" in mode

        if mode == "w":
            self.currentFile = xbmcvfs.File(filename, "wb")
        else:
            self.currentFile = xbmcvfs.File(filename)

        Globals.log("VFSFile: Opening " + filename, xbmc.LOGDEBUG)

        if self.currentFile == None:
            Globals.log("VFSFile: Couldnt open " + filename, xbmc.LOGERROR)

    def read(self, bytes):
        if self.binary:
            # readBytes() returns a bytearray, which struct.unpack and slicing
            # both accept - the raw bytes the parsers expect.
            return self.currentFile.readBytes(bytes)
        return self.currentFile.read(bytes)

    def write(self, data):
        # Kodi's File.write wants bytes on either Python. Asking "is this
        # str" only answers correctly on one of them: on Python 3 str is the
        # text type, but on Krypton's Python 2 str *is* bytes and the text
        # type is unicode -- so a unicode string sailed past that test and
        # reached Kodi unconverted, which is the TypeError this raised on
        # every settings write.
        #
        # Asking "is this already bytes" is the same question phrased so both
        # answer it: Python 2 str passes through as the bytes it already is,
        # Python 2 unicode and Python 3 str both get encoded.
        if isinstance(data, (bytes, bytearray)):
            return self.currentFile.write(data)
        return self.currentFile.write(data.encode("utf-8"))

    def close(self):
        return self.currentFile.close()

    def seek(self, bytes, offset):
        return self.currentFile.seek(bytes, offset)

    def size(self):
        loc = self.currentFile.size()
        return loc

    def readlines(self):
        return self.currentFile.read().split("\n")

    def tell(self):
        loc = self.currentFile.seek(0, 1)
        return loc


class BufferedReadFile(object):
    """Block-cached reads over an opened binary VFSFile, for the duration
    parsers.

    The parsers read headers a byte or a few bytes at a time, interleaved
    with seeks -- over NFS each of those reads can be a network round-trip.
    This serves them from aligned blocks instead, while keeping every
    observable result exactly what the plain file gives:

    - read(n) returns the bytes at the current position, as one slice of a
      block read at an aligned offset at or before it (a short block only
      at end of file, so the slice is what read(n) itself would return,
      short reads included). n <= 0 goes straight to the file.
    - The logical position is tracked here. The real file is moved back to
      it ("synced") before any call that depends on its position.
    - seek() to an offset already proven to lie inside the file (0 up to
      the end of the data read so far) is answered here; any other seek is
      handed to the file unchanged, after a sync, with its own return value
      and its own failure behaviour.
    - tell() returns the tracked position (the file's, if unknown).
    """

    BLOCK = 65536

    def __init__(self, fle, block=BLOCK):
        self._f = fle
        self._block = block
        self._buf = None
        self._bufstart = 0
        self._pos = None  # logical position; None = ask the file
        self._dirty = False  # the file's own position may differ from _pos
        self._known = 0  # every offset in [0, _known] lies within the file

    def _where(self):
        if self._pos is None:
            self._pos = self._f.tell()
            self._dirty = False

        return self._pos

    def _sync(self):
        if self._dirty:
            self._f.seek(self._pos, 0)
            self._dirty = False

    def read(self, n):
        pos = self._where()

        if n <= 0:
            self._sync()
            self._pos = None
            return self._f.read(n)

        buf = self._buf

        if buf is not None:
            off = pos - self._bufstart

            if off >= 0 and off + n <= len(buf):
                self._pos = pos + n
                self._dirty = True
                return buf[off : off + n]

        start = pos - pos % self._block

        if self._f.seek(start, 0) != start:
            # Could not get to the block start: read exactly as asked.
            self._buf = None
            self._f.seek(pos, 0)
            self._dirty = False
            self._pos = None
            return self._f.read(n)

        data = self._f.read(max(self._block, pos + n - start))
        self._buf = data
        self._bufstart = start
        end = start + len(data)

        if end > self._known:
            self._known = end

        out = data[pos - start : pos - start + n]
        self._pos = pos + len(out)
        self._dirty = self._pos != end
        return out

    def seek(self, offset, whence=0):
        if whence == 0 or whence == 1:
            target = offset if whence == 0 else self._where() + offset

            if 0 <= target <= self._known:
                self._pos = target
                self._dirty = True
                return target

        self._sync()
        ret = self._f.seek(offset, whence)

        try:
            ok = ret >= 0
        except TypeError:
            ok = False

        self._pos = ret if ok else None
        self._dirty = False
        return ret

    def tell(self):
        return self._where()

    def size(self):
        return self._f.size()

    def close(self):
        return self._f.close()


class FileLock:
    def __init__(self):
        random.seed()
        FileAccess.makedirs(Globals.LOCK_LOC)
        self.lockFileName = Globals.LOCK_LOC + FILE_LOCK_NAME
        self.lockedList = []
        self.refreshLocksTimer = threading.Timer(4.0, self.refreshLocks)
        self.refreshLocksTimer.name = "RefreshLocks"
        self.refreshLocksTimer.start()
        self.isExiting = False
        self.grabSemaphore = threading.BoundedSemaphore()
        self.listSemaphore = threading.BoundedSemaphore()
        self.log("FileLock instance")

    def close(self):
        self.log("close")
        self.isExiting = True

        if self.refreshLocksTimer.isAlive():
            try:
                self.refreshLocksTimer.cancel()
                self.refreshLocksTimer.join()
            except:
                pass

        for item in self.lockedList:
            self.unlockFile(item)

    def log(self, msg, level=xbmc.LOGDEBUG):
        Globals.log("FileLock: " + msg, level)

    def refreshLocks(self):
        self.log("refreshLocks")

        for item in self.lockedList:
            if self.isExiting:
                self.log("IsExiting")
                return False

            self.lockFile(item, True)

        self.refreshLocksTimer = threading.Timer(4.0, self.refreshLocks)

        if self.isExiting == False:
            self.refreshLocksTimer.name = "RefreshLocks"
            self.refreshLocksTimer.start()
            return True

        return False

    def lockFile(self, filename, block=False):
        self.log("lockFile " + filename)
        curval = -1
        attempts = 0
        fle = 0
        filename = filename.lower()
        locked = True
        lines = []

        while locked == True and attempts < FILE_LOCK_MAX_FILE_TIMEOUT:
            locked = False

            if curval > -1:
                self.releaseLockFile()
                self.grabSemaphore.release()
                time.sleep(1)

            self.grabSemaphore.acquire()

            if self.grabLockFile() == False:
                self.grabSemaphore.release()
                return False

            try:
                fle = FileAccess.open(self.lockName, "r")
            except:
                self.log("Unable to open the lock file")
                self.releaseLockFile()
                self.grabSemaphore.release()
                return False

            lines = fle.readlines()
            fle.close()
            val = self.findLockEntry(lines, filename)

            # If the file is locked:
            if val > -1:
                locked = True

                # If we're the ones that have the file locked, allow overriding it
                for item in self.lockedList:
                    if item == filename:
                        locked = False
                        block = False
                        break

                if curval == -1:
                    curval = val
                else:
                    if curval == val:
                        attempts += 1
                    else:
                        if block == False:
                            self.releaseLockFile()
                            self.grabSemaphore.release()
                            self.log("File is locked")
                            return False

                        curval = val
                        attempts = 0

        self.log("File is unlocked")
        self.writeLockEntry(lines, filename)
        self.releaseLockFile()
        existing = False

        for item in self.lockedList:
            if item == filename:
                existing = True
                break

        if existing == False:
            self.lockedList.append(filename)

        self.grabSemaphore.release()
        return True

    def grabLockFile(self):
        self.log("grabLockFile")

        # Wait a maximum of 20 seconds to grab file-lock file.  This long
        # timeout should help prevent issues with an old cache.
        for i in range(40):
            # Cycle file names in case one of them is sitting around in the directory
            self.lockName = Globals.LOCK_LOC + str(random.randint(1, 60000)) + ".lock"

            try:
                FileAccess.rename(self.lockFileName, self.lockName)
                fle = FileAccess.open(self.lockName, "r")
                fle.close()
                return True
            except:
                time.sleep(0.5)

        self.log("Creating lock file")

        try:
            fle = FileAccess.open(self.lockName, "w")
            fle.close()
        except:
            self.log("Unable to create a lock file")
            return False

        return True

    def releaseLockFile(self):
        self.log("releaseLockFile")

        # Move the file back to the original lock file name
        try:
            FileAccess.rename(self.lockName, self.lockFileName)
        except:
            self.log("Unable to rename the file back to the original name")
            return False

        return True

    def writeLockEntry(self, lines, filename, addentry=True):
        self.log("writeLockEntry")
        # Make sure the entry doesn't exist.  This should only be the case
        # when the attempts count times out
        self.removeLockEntry(lines, filename)

        if addentry:
            try:
                lines.append(str(random.randint(1, 60000)) + "," + filename + "\n")
            except:
                return False

        try:
            fle = FileAccess.open(self.lockName, "w")
        except:
            self.log("Unable to open the lock file for writing")
            return False

        flewrite = ""

        for line in lines:
            flewrite += line

        try:
            fle.write(flewrite)
        except:
            self.log("Exception writing to the log file")

        fle.close()

    def findLockEntry(self, lines, filename):
        self.log("findLockEntry")

        # Read the file
        for line in lines:
            # Format is 'random value,filename'
            index = line.find(",")
            flenme = ""
            setval = -1

            # Valid line, get the value and filename
            if index > -1:
                try:
                    setval = int(line[:index])
                    flenme = line[index + 1 :].strip()
                except:
                    setval = -1
                    flenme = ""

            # The lock already exists
            if flenme == filename:
                self.log("entry exists, val is " + str(setval))
                return setval

        return -1

    def removeLockEntry(self, lines, filename):
        self.log("removeLockEntry")
        realindex = 0

        for i in range(len(lines)):
            index = lines[realindex].find(filename)

            if index > -1:
                del lines[realindex]
                realindex -= 1

            realindex += 1

    def unlockFile(self, filename):
        self.log("unlockFile " + filename)
        filename = filename.lower()
        found = False
        realindex = 0
        # First make sure we actually own the lock
        # Remove it from the list if we do
        self.listSemaphore.acquire()

        for i in range(len(self.lockedList)):
            if self.lockedList[realindex] == filename:
                del self.lockedList[realindex]
                found = True
                realindex -= 1

            realindex += 1

        self.listSemaphore.release()

        if found == False:
            self.log("Lock not found")
            return False

        self.grabSemaphore.acquire()

        if self.grabLockFile() == False:
            self.grabSemaphore.release()
            return False

        try:
            fle = FileAccess.open(self.lockName, "r")
        except:
            self.log("Unable to open the lock file")
            self.releaseLockFile()
            self.grabSemaphore.release()
            return False

        lines = fle.readlines()
        fle.close()
        self.writeLockEntry(lines, filename, False)
        self.releaseLockFile()
        self.grabSemaphore.release()
        return True

    def isFileLocked(self, filename, block=False):
        self.log("isFileLocked " + filename)
        filename = filename.lower()
        self.grabSemaphore.acquire()

        if self.grabLockFile() == False:
            self.grabSemaphore.release()
            return True

        try:
            fle = FileAccess.open(self.lockName, "r")
        except:
            self.log("Unable to open the lock file")
            self.releaseLockFile()
            self.grabSemaphore.release()
            return True

        lines = fle.readlines()
        fle.close()
        retval = False

        if self.findLockEntry(lines, filename) > -1:
            retval = True

        self.releaseLockFile()
        self.grabSemaphore.release()
        return retval
