"""The server the channels play from (the NAS), watched so nothing on the box waits on it while it's down.

The shares are NFS mounts the box makes when first used (carry.NFS_OPTIONS: systemd's automount, soft). With the
server off, every look at a file on them -- a channel starting, a poster, On Demand's folders, Channel 99 -- waits
for the mount to time out, up to a minute each, and the screen's thread with it. Paragon Home asks that thread what
the television is doing, so it stalled too (the owner, 2026-12-30: "Paragon Home definitely doesn't work when the
NAS is offline").

So the server is knocked on (its NFS port, 2049) every CHECK_SECONDS from a thread of its own. Missed MISSES times
in a row (once, at the box's start: nothing has used the shares yet), its shares are taken off -- unmounted, and
their automount stopped -- and the folders they were on are empty folders: a look there answers "no such file" at
once. The library keeps what it had from them (Station._scan_mount: an empty share is one that can't be read), and
channels skip what they can't play. Answered again, the automounts start again and the next look mounts the share.

    python -m pr7tv.system.nas_watch        what it finds, once (for trying it on a box)
"""

import logging
import socket
import subprocess
import sys
import threading
import time

from .carry import FSTAB_MARK

log = logging.getLogger("pr7tv.nas")

PORT = 2049                 # NFS
CHECK_SECONDS = 10.0
KNOCK_TIMEOUT = 2.0
MISSES = 2


def mounts(fstab="/etc/fstab"):
    """[(server, local folder)] for the shares in the box's fstab (its PR7-TV block: carry.fstab_with)."""
    try:
        with open(fstab, encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return []
    if FSTAB_MARK not in text:
        return []
    found = []
    for line in text.split(FSTAB_MARK, 1)[1].splitlines():
        fields = line.split()
        if len(fields) >= 3 and not fields[0].startswith("#") and fields[2].startswith("nfs") and ":" in fields[0]:
            found.append((fields[0].split(":", 1)[0], fields[1]))
    return found


def knock(server, port=PORT, timeout=KNOCK_TIMEOUT):
    """The server answers on its NFS port (a refusal counts: it's there)."""
    try:
        socket.create_connection((server, port), timeout).close()
        return True
    except ConnectionRefusedError:
        return True
    except OSError:
        return False


def unit(local, suffix, run=subprocess.run):
    """systemd's name for the mount at `local` ("/mnt/pr7tv/TV Shows" -> "mnt-pr7tv-TV\\x20Shows.automount")."""
    try:
        done = run(["systemd-escape", "-p", "--suffix=" + suffix, local], stdout=subprocess.PIPE,
                   stderr=subprocess.DEVNULL, timeout=10)
        name = done.stdout.decode().strip()
        if name:
            return name
    except (OSError, subprocess.SubprocessError, AttributeError):
        pass
    return local.strip("/").replace("/", "-") + "." + suffix


class NasWatch:
    """Knocks on each server its shares are on; takes a server's shares off while it's down, back when it's up.
    notify(message) for the television's notices (from this thread: the app shows them on its own)."""

    def __init__(self, shares, run=subprocess.run, knock=knock, notify=None, clock=time.monotonic):
        self.shares = list(shares)
        self.run = run
        self.knock = knock
        self.notify = notify or (lambda message: None)
        self.clock = clock
        self.servers = sorted({server for server, _local in self.shares})
        self.misses = {server: 0 for server in self.servers}
        self.down = set()
        self._stop = threading.Event()
        self._thread = None

    def is_down(self, server):
        return server in self.down

    def check(self, misses=MISSES):
        """One round. `misses`: how many in a row make a server down (1 at the start). The servers that changed."""
        changed = []
        for server in self.servers:
            if self.knock(server):
                self.misses[server] = 0
                if server in self.down:
                    self._bring_up(server)
                    changed.append(server)
                continue
            self.misses[server] += 1
            if server not in self.down and self.misses[server] >= misses:
                self._take_down(server)
                changed.append(server)
        return changed

    def _locals(self, server):
        return [local for name, local in self.shares if name == server]

    def _quietly(self, command):
        try:
            self.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        except (OSError, subprocess.SubprocessError) as error:
            log.warning("%s: %s", " ".join(command), error)

    def _take_down(self, server):
        self.down.add(server)
        log.warning("the server %s isn't answering: its shares are off until it is (%s)", server,
                    ", ".join(self._locals(server)))
        for local in self._locals(server):
            # the mount itself (forced and lazy: a look that's already waiting on it gives up), then the automount,
            # so the next look finds an empty folder rather than mounting again and waiting
            self._quietly(["umount", "-f", "-l", local])
            self._quietly(["systemctl", "stop", "--no-block", unit(local, "automount", self.run),
                           unit(local, "mount", self.run)])
        self.notify("The server %s isn't answering: channels that play from it are off until it's back" % server)

    def _bring_up(self, server):
        self.down.discard(server)
        log.info("the server %s is back: its shares are on again", server)
        for local in self._locals(server):
            self._quietly(["systemctl", "start", "--no-block", unit(local, "automount", self.run)])
        self.notify("The server %s is back" % server)

    def start(self):
        """The first look now, on the caller's thread (before the app touches the shares), then every
        CHECK_SECONDS on a thread of its own. Nothing to watch: nothing started."""
        if not self.servers:
            return self
        self.check(misses=1)
        self._thread = threading.Thread(target=self._loop, name="NAS watch", daemon=True)
        self._thread.start()
        return self

    def _loop(self):
        while not self._stop.wait(CHECK_SECONDS):
            try:
                self.check()
            except Exception:                         # noqa: BLE001 - the watch must keep watching
                log.exception("NAS watch")

    def stop(self):
        self._stop.set()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    shares = mounts()
    for server in sorted({server for server, _local in shares}):
        print("%s: %s" % (server, "answering" if knock(server) else "NOT answering"))
    for server, local in shares:
        print("  %s  (%s, %s)" % (local, unit(local, "automount"), unit(local, "mount")))
    sys.exit(0)
