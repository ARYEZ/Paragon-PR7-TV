"""Kodi's virtual filesystem (xbmcvfs) for Paragon Transit on a PR7-TV box: the same paths, reached without Kodi.

Transit copies folders between boxes through xbmcvfs, with addresses as Kodi takes them:

    special://home/addons/...           this box (Kodi's special paths, as kodi.py translates them)
    /storage/...                        this box
    smb://10.0.0.99/Userdata/...        a box's Samba share (LibreELEC's), here: SSH to that box, the share's folder
    smb://10.0.0.99/                    that box's shares, as Kodi's SMB lists them
    sftp://[user[:password]@]host/path  SSH, the path as given
    nfs://host/export/path              through this box's own NFS mount of that export, if it has one

A PR7-TV box runs no Samba, but it keeps LibreELEC's /storage layout and SSH as root, and the boxes have each
other's keys (master <-> satellites, as Paragon TV's push already needs). So smb://HOST/<Share>/rest becomes rest
under the share's folder on HOST, over ssh. The share's folder is LibreELEC's (SHARES, from LibreELEC's own
packages/network/samba/config/smb.conf, "samba.conf v4"), with the box's own /storage/.config/samba.conf over it
when it has one (LibreELEC reads that file in place of its default; the owner's [Home] share, /storage/.kodi, which
Transit's fixed slots hang off, is in it, and in OWNERS_SHARES in case it can't be read). It works the same against a
box still on LibreELEC, which has SSH on.

Only the command-line tools: ssh (BatchMode, a 5 s ConnectTimeout, new host keys accepted, one shared connection
per box for a minute: ControlMaster), sshpass for an sftp:// address with a password in it, and tar for copying a
folder's worth of files in one go (Batch).

Transit's own rules stay as they are: a copy overwrites and never deletes, and it decides what is copied (its
survey, its .git / __pycache__ / .pyc skips). Batch only changes how the files it asks for travel: the files of one
folder in one tar over ssh instead of a connection each (runner.py hands Transit's plan over before its copy).
"""

import collections
import logging
import os
import re
import shlex
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import types
import urllib.parse

log = logging.getLogger("pr7tv.transit")

# LibreELEC's shares (packages/network/samba/config/smb.conf, "samba.conf v4"), in its order
SHARES = [("Update", "/storage/.update"), ("Videos", "/storage/videos"), ("Music", "/storage/music"),
          ("TV Shows", "/storage/tvshows"), ("Recordings", "/storage/recordings"),
          ("Downloads", "/storage/downloads"), ("Pictures", "/storage/pictures"), ("Emulators", "/storage/emulators"),
          ("Configfiles", "/storage/.config"), ("Userdata", "/storage/.kodi/userdata"),
          ("Screenshots", "/storage/screenshots"), ("Logfiles", "/storage/logfiles"), ("Backup", "/storage/backup"),
          ("Picons", "/storage/picons")]
# The owner's boxes add [Home] = /storage/.kodi (Transit's README: "LibreELEC, whose [Home] share is /storage/.kodi";
# its log and userdata slots are Home/temp and Home/userdata). Used when a box's own samba.conf can't be read.
OWNERS_SHARES = [("Home", "/storage/.kodi")]
SAMBA_CONF = "/storage/.config/samba.conf"
NOT_SHARES = {"global", "homes", "printers", "print$", "ipc$"}

SSH_OPTIONS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-o", "StrictHostKeyChecking=accept-new",
               "-o", "ControlMaster=auto", "-o", "ControlPersist=60",
               "-o", "ControlPath=%s/pr7tv-transit-%%C" % tempfile.gettempdir(), "-o", "LogLevel=ERROR"]
COMMAND_SECONDS = 60          # a listing, a mkdir, a stat: anything but a copy
LISTING_SECONDS = 10          # a folder's listing answers stat / exists for its files this long (unless written to)
SHARES_SECONDS = 300          # a box's share table, read from it
BATCH_FILES = 200             # at most this many files in one tar
BATCH_BYTES = 64 * 1024 * 1024

Target = collections.namedtuple("Target", "host user password port")


def parse_samba(text):
    """[(share, path)] from a samba.conf, in its order: the sections with a path, not [global] / [homes] / [printers]."""
    shares, name = [], None
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "#;":
            continue
        section = re.fullmatch(r"\[(.+)\]", line)
        if section:
            name = section.group(1).strip()
            continue
        key, _, value = line.partition("=")
        if name and name.lower() not in NOT_SHARES and key.strip().lower() == "path" and value.strip():
            shares.append((name, value.strip()))
    return shares


def share_table(conf_text=None):
    """The shares a box offers: its own samba.conf when there is one, else LibreELEC's, with the owner's Home."""
    found = parse_samba(conf_text) if conf_text else []
    if not found:
        found = list(SHARES)
    known = {name.lower() for name, _path in found}
    return found + [(name, path) for name, path in OWNERS_SHARES if name.lower() not in known]


def split_url(url):
    """(scheme, Target, path) for scheme://[user[:password]@]host[:port]/path; the path url-unquoted."""
    scheme, _, rest = url.partition("://")
    authority, _, path = rest.partition("/")
    user = password = None
    if "@" in authority:
        credentials, _, authority = authority.rpartition("@")
        user, _, password = credentials.partition(":")
        user, password = urllib.parse.unquote(user) or None, urllib.parse.unquote(password) or None
    port = None
    if authority.startswith("["):
        host, _, tail = authority[1:].partition("]")
        if tail.startswith(":") and tail[1:].isdigit():
            port = int(tail[1:])
    else:
        host, _, tail = authority.partition(":")
        if tail.isdigit():
            port = int(tail)
    return scheme.lower(), Target(host, user, password, port), urllib.parse.unquote(path)


def nfs_mounts(read=lambda: open("/proc/mounts", encoding="utf-8", errors="replace").read()):
    """{(host, export): local folder} for this box's NFS mounts."""
    found = {}
    try:
        text = read()
    except OSError:
        return found
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2].startswith("nfs") and ":" in parts[0]:
            host, _, export = parts[0].partition(":")
            found[(host, export.rstrip("/") or "/")] = parts[1].replace("\\040", " ")
    return found


def own_addresses():
    """The names and addresses this box answers to: an smb:// address of its own is a folder here."""
    found = {"127.0.0.1", "localhost", "::1"}
    try:
        found.add(socket.gethostname().lower())
    except OSError:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("10.255.255.255", 1))
        found.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    return found


class Place:
    """Where a path is: kind "local" (path here), "remote" (path on target, over ssh), "shares" (target's share
    list: smb://host/), or None (nowhere PR7-TV can reach: why says so)."""

    def __init__(self, kind, path="", target=None, why=""):
        self.kind, self.path, self.target, self.why = kind, path, target, why

    def key(self):
        return (self.kind, self.target.host if self.target else None, self.path)


class Ssh:
    """How a command reaches a box. argv(target, command) -> the command line; tests stand in for it."""

    def argv(self, target, command):
        options = list(SSH_OPTIONS)
        if target.password:
            options[:2] = ["-o", "PubkeyAuthentication=no"]        # the password, not BatchMode's keys only
        line = ["ssh"] + options + (["-p", str(target.port)] if target.port else [])
        line += ["%s@%s" % (target.user or "root", target.host), command]
        # sshpass reads the password from SSHPASS (env): never on the command line, where ps shows it
        return ["sshpass", "-e"] + line if target.password else line

    def env(self, target):
        return dict(os.environ, SSHPASS=target.password) if target.password else None


class Vfs:
    def __init__(self, translate, storage="/storage", ssh=None, local_names=None, mounts=nfs_mounts,
                 clock=time.monotonic):
        self.translate = translate
        self.storage = storage
        self.ssh = ssh or Ssh()
        self.local_names = local_names if local_names is not None else own_addresses()
        self.mounts = mounts
        self.clock = clock
        self.lock = threading.Lock()
        self.listings = {}            # (host, folder) -> (when, {name: (is_folder, size)})
        self.tables = {}              # host -> (when, [(share, path)]) for boxes that answered
        self.batch = None             # Batch: Transit's next folder copy, its files sent a folder at a time

    # -- where a path is --------------------------------------------------------------------------------------

    def place(self, path):
        path = str(path or "")
        if path.startswith("special://"):
            path = self.translate(path)
        if "://" not in path:
            return Place("local", path) if path else Place(None, why="no path")
        scheme, target, rest = split_url(path)
        if scheme == "smb":
            if not target.host:
                return Place(None, why="no box in %s" % path)
            target = Target(target.host, "root", None, None)      # the share's user is Samba's, not SSH's
            here = target.host.lower() in self.local_names
            share, _, sub = rest.strip("/").partition("/")
            if not share:
                return Place("shares", target=target)
            table = self.local_table() if here else self.remote_table(target)
            if table is None:
                return Place(None, target=target, why="%s can't be reached" % target.host)
            folder = next((p for name, p in table if name.lower() == share.lower()), None)
            if folder is None:
                return Place(None, target=target, why="%s has no share called %s" % (target.host, share))
            full = folder.rstrip("/") + ("/" + sub if sub else "")
            if path.endswith("/") and sub:
                full += "/"
            if here:
                return Place("local", self._here(full))
            return Place("remote", full, target)
        if scheme in ("sftp", "ssh"):
            target = Target(target.host, target.user or "root", target.password, target.port)
            if target.host.lower() in self.local_names and not target.password:
                return Place("local", "/" + rest)
            return Place("remote", "/" + rest, target)
        if scheme == "nfs":
            wanted = "/" + rest.strip("/")
            best = None
            for (host, export), local in self.mounts().items():
                if host == target.host and (wanted == export or wanted.startswith(export.rstrip("/") + "/")):
                    if best is None or len(export) > len(best[0]):
                        best = (export, local)
            if best is None:
                return Place(None, why="this box has no mount of %s" % path)
            return Place("local", best[1] + wanted[len(best[0].rstrip("/")):])
        return Place(None, why="%s:// isn't reachable from PR7-TV" % scheme)

    def _here(self, path):
        """A /storage path of a share on this box, under this box's storage (the tests' is a folder)."""
        if self.storage != "/storage" and (path == "/storage" or path.startswith("/storage/")):
            return self.storage + path[len("/storage"):]
        return path

    def local_table(self):
        try:
            with open(self._here(SAMBA_CONF), encoding="utf-8", errors="replace") as handle:
                return share_table(handle.read())
        except OSError:
            return share_table()

    def remote_table(self, target):
        """The box's shares (its samba.conf, else LibreELEC's): None when the box doesn't answer."""
        with self.lock:
            known = self.tables.get(target.host)
        if known and self.clock() - known[0] < SHARES_SECONDS:
            return known[1]
        code, out, _err = self.run(target, "cat %s 2>/dev/null; true" % shlex.quote(SAMBA_CONF))
        if code != 0:
            return None
        table = share_table(out.decode("utf-8", "replace"))
        with self.lock:
            self.tables[target.host] = (self.clock(), table)
        return table

    # -- running a command on a box ---------------------------------------------------------------------------

    def run(self, target, command, data=None, timeout=COMMAND_SECONDS):
        """(exit code, stdout, stderr) of `command` (sh) on the box; 255 when ssh itself fails."""
        try:
            done = subprocess.run(self.ssh.argv(target, command), input=data, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, timeout=timeout, env=self.ssh.env(target))
        except (OSError, subprocess.TimeoutExpired) as error:
            log.warning("transit: %s on %s: %s", command.split(" ", 1)[0], target.host, error)
            return 255, b"", str(error).encode()
        if done.returncode == 255:
            log.warning("transit: ssh to %s: %s", target.host, done.stderr.decode("utf-8", "replace").strip())
        return done.returncode, done.stdout, done.stderr

    def _forget(self, place):
        """A write to a box: its listings may be out of date."""
        with self.lock:
            for key in [k for k in self.listings if k[0] == place.target.host]:
                del self.listings[key]

    # -- reading ------------------------------------------------------------------------------------------------

    # one line per entry: "d 0 <name>" or "f <size> <name>" (busybox's sh and stat on LibreELEC, dash on PR7-TV)
    LIST = ("cd FOLDER || exit 3; for f in * .[!.]* ..?*; do [ -e \"$f\" ] || continue; "
            "if [ -d \"$f\" ]; then printf 'd 0 %s\\n' \"$f\"; else "
            "printf 'f %s %s\\n' \"$(stat -L -c %s \"$f\" 2>/dev/null || wc -c < \"$f\" | tr -d ' ')\" \"$f\"; fi; done")

    def _listing(self, place):
        """{name: (is_folder, size)} of a remote folder, or None if it can't be listed."""
        folder = place.path.rstrip("/") or "/"
        key = (place.target.host, folder)
        with self.lock:
            known = self.listings.get(key)
        if known and self.clock() - known[0] < LISTING_SECONDS:
            return known[1]
        code, out, _err = self.run(place.target, self.LIST.replace("FOLDER", shlex.quote(folder)))
        if code != 0:
            return None
        found = {}
        for line in out.decode("utf-8", "replace").split("\n"):
            kind, _, rest = line.partition(" ")
            size, _, name = rest.partition(" ")
            if kind in ("d", "f") and name:
                found[name] = (kind == "d", int(size) if size.strip().isdigit() else 0)
        with self.lock:
            self.listings[key] = (self.clock(), found)
        return found

    def _known(self, place):
        """(is_folder, size) from a recent listing of the folder above, or None if it wasn't listed."""
        bare = place.path.rstrip("/")
        parent, _, name = bare.rpartition("/")
        with self.lock:
            known = self.listings.get((place.target.host, parent or "/"))
        if not known or self.clock() - known[0] >= LISTING_SECONDS or not name:
            return None
        return known[1].get(name, False)

    def exists(self, path):
        place = self.place(path)
        if place.kind == "local":
            return os.path.exists(place.path)
        if place.kind == "shares":
            return place.target.host.lower() in self.local_names or self.remote_table(place.target) is not None
        if place.kind != "remote":
            return False
        known = self._known(place)
        if known is None:
            # the folder above, listed once (and kept a while): one question answers the path with and without
            # its slash, and its neighbours (Transit asks both ways, for every folder of a copy)
            parent, _, name = place.path.rstrip("/").rpartition("/")
            if not name:
                return self.run(place.target, "test -e %s" % shlex.quote(place.path))[0] == 0
            listing = self._listing(Place("remote", parent or "/", place.target))
            known = listing.get(name, False) if listing is not None else False
        if known is False:
            return False
        return known[0] or not place.path.endswith("/")

    def listdir(self, path):
        place = self.place(path)
        if place.kind == "local":
            dirs, files = [], []
            try:
                with os.scandir(place.path) as entries:
                    for entry in entries:
                        try:
                            (dirs if entry.is_dir() else files).append(entry.name)
                        except OSError:
                            files.append(entry.name)
            except OSError:
                pass
            return sorted(dirs), sorted(files)
        if place.kind == "shares":
            table = self.local_table() if place.target.host.lower() in self.local_names else \
                self.remote_table(place.target)
            return ([name for name, _path in table] if table else []), []
        if place.kind != "remote":
            return [], []
        found = self._listing(place)
        if found is None:
            return [], []
        return (sorted(n for n, (d, _s) in found.items() if d), sorted(n for n, (d, _s) in found.items() if not d))

    def stat(self, path):
        """(size, mtime) or raise OSError."""
        place = self.place(path)
        if place.kind == "local":
            info = os.stat(place.path)
            return info.st_size, int(info.st_mtime)
        if place.kind != "remote":
            raise OSError(place.why or "not a file")
        known = self._known(place)
        if known:
            return known[1], 0
        code, out, _err = self.run(place.target, "stat -L -c '%%s %%Y' %s" % shlex.quote(place.path))
        parts = out.decode("ascii", "replace").split()
        if code != 0 or len(parts) < 2:
            raise OSError("%s isn't there" % path)
        return int(parts[0]), int(parts[1])

    def read(self, path):
        place = self.place(path)
        if place.kind == "local":
            with open(place.path, "rb") as handle:
                return handle.read()
        if place.kind != "remote":
            raise OSError(place.why)
        code, out, err = self.run(place.target, "cat %s" % shlex.quote(place.path.rstrip("/")), timeout=None)
        if code != 0:
            raise OSError(err.decode("utf-8", "replace").strip() or "can't read %s" % path)
        return out

    # -- writing ------------------------------------------------------------------------------------------------

    def write(self, path, data):
        place = self.place(path)
        if place.kind == "local":
            with open(place.path, "wb") as handle:
                handle.write(data)
            return True
        if place.kind != "remote":
            return False
        self._forget(place)
        return self.run(place.target, "cat > %s" % shlex.quote(place.path.rstrip("/")), data=data,
                        timeout=None)[0] == 0

    def mkdir(self, path, parents=False):
        place = self.place(path)
        if place.kind == "local":
            try:
                (os.makedirs if parents else os.mkdir)(place.path.rstrip("/") or "/")
                return True
            except FileExistsError:
                return parents
            except OSError:
                return False
        if place.kind != "remote":
            return False                  # a share (smb://box/) can't be made, nor anywhere PR7-TV can't reach
        self._forget(place)
        return self.run(place.target, "mkdir %s%s" % ("-p " if parents else "",
                                                       shlex.quote(place.path.rstrip("/"))))[0] == 0

    def rmdir(self, path):
        place = self.place(path)
        if place.kind == "local":
            try:
                os.rmdir(place.path)
                return True
            except OSError:
                return False
        if place.kind != "remote":
            return False
        self._forget(place)
        return self.run(place.target, "rmdir %s" % shlex.quote(place.path.rstrip("/")))[0] == 0

    def delete(self, path):
        """A file, never a folder (Kodi's xbmcvfs.delete)."""
        place = self.place(path)
        if place.kind == "local":
            if os.path.isdir(place.path):
                return False
            try:
                os.remove(place.path)
                return True
            except OSError:
                return False
        if place.kind != "remote":
            return False
        self._forget(place)
        quoted = shlex.quote(place.path.rstrip("/"))
        return self.run(place.target, "test ! -d %s && rm %s" % (quoted, quoted))[0] == 0

    def rename(self, source, target):
        left, right = self.place(source), self.place(target)
        if left.kind == right.kind == "local":
            try:
                os.replace(left.path, right.path)
                return True
            except OSError:
                return False
        if left.kind == right.kind == "remote" and left.target.host == right.target.host:
            self._forget(left)
            return self.run(left.target, "mv %s %s" % (shlex.quote(left.path), shlex.quote(right.path)))[0] == 0
        return self.copy(source, target) and self.delete(source)

    def copy(self, source, target):
        """One file, overwriting (Kodi's xbmcvfs.copy). From a Batch when it's one of its files."""
        batch = self.batch
        if batch is not None:
            done = batch.take(source, target)
            if done is not None:
                return done
        return self._copy_one(source, target)

    def _copy_one(self, source, target):
        left, right = self.place(source), self.place(target)
        if left.kind == right.kind == "local":
            try:
                shutil.copyfile(left.path, right.path)
                return True
            except OSError:
                return False
        if left.kind not in ("local", "remote") or right.kind not in ("local", "remote"):
            return False
        # into a part file beside it, put in place only once all of it came: a box that's off, or a read that
        # fails, leaves the file that was there as it was
        final = right.path.rstrip("/")
        part = final + ".pr7tv-part"
        reader = self._reader(left, "cat %s" % shlex.quote(left.path.rstrip("/")))
        if right.kind == "local":
            ok = self._pipe(reader, ("file", part))
            try:
                os.replace(part, final) if ok else os.remove(part)
            except OSError:
                ok = False
            return ok
        self._forget(right)
        ok = self._pipe(reader, ("command", self.ssh.argv(right.target, "cat > %s" % shlex.quote(part)),
                                 self.ssh.env(right.target)))
        finish = "mv -f %s %s" % (shlex.quote(part), shlex.quote(final)) if ok else "rm -f %s" % shlex.quote(part)
        return self.run(right.target, finish)[0] == 0 and ok

    # -- streams: a file or a command's output into a file or a command's input -------------------------------

    def _reader(self, place, command):
        if place.kind == "local":
            return ("file", place.path)
        return ("command", self.ssh.argv(place.target, command), self.ssh.env(place.target))

    @staticmethod
    def _pipe(reader, writer):
        """Run reader into writer; True when both ends finished cleanly."""
        opened, processes = [], []
        try:
            if reader[0] == "file":
                source = open(reader[1], "rb")
                opened.append(source)
            else:
                first = subprocess.Popen(reader[1], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                         stdin=subprocess.DEVNULL, env=reader[2])
                processes.append(first)
                source = first.stdout
            if writer[0] == "file":
                with open(writer[1], "wb") as sink:
                    shutil.copyfileobj(source, sink, 1024 * 1024)
            else:
                second = subprocess.Popen(writer[1], stdin=source, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL, env=writer[2])
                processes.append(second)
                if processes[0] is not second:
                    source.close()            # the reader's pipe is the writer's now
            return all(process.wait() == 0 for process in processes)
        except OSError as error:
            log.warning("transit: copying: %s", error)
            for process in processes:
                process.kill()
            return False
        finally:
            for handle in opened:
                handle.close()

    def copy_files(self, source_root, target_root, rels):
        """rels (paths under source_root) to the same paths under target_root, in one tar from one end to the
        other. True when all of them got there; False (and nothing to say which) otherwise."""
        left, right = self.place(source_root), self.place(target_root)
        if left.kind not in ("local", "remote") or right.kind not in ("local", "remote"):
            return False
        names = " ".join(shlex.quote("./" + rel) for rel in rels)
        create = "tar -C %s -chf - %s" % (shlex.quote(left.path.rstrip("/") or "/"), names)
        extract = "tar -C %s -xmf -" % shlex.quote(right.path.rstrip("/") or "/")
        if right.kind == "remote":
            self._forget(right)
        reader = (("command", ["sh", "-c", create], None) if left.kind == "local"
                  else ("command", self.ssh.argv(left.target, create), self.ssh.env(left.target)))
        writer = (("command", ["sh", "-c", extract], None) if right.kind == "local"
                  else ("command", self.ssh.argv(right.target, extract), self.ssh.env(right.target)))
        return self._pipe(reader, writer)

    def start_batch(self, source_root, target_root, files):
        """Transit's copy_tree is about to copy these files ([(rel, size)]: its plan, in its order): the files of
        each folder go together, when the first of them is asked for. Only when a box is at one end (a copy here
        is quick)."""
        ends = (self.place(source_root).kind, self.place(target_root).kind)
        if "remote" in ends and all(end in ("local", "remote") for end in ends):
            self.batch = Batch(self, source_root, target_root, files)
        else:
            self.batch = None

    def end_batch(self):
        self.batch = None


class Batch:
    """One copy_tree's files, sent a folder at a time: copy() of the first file of a run of files in the same folder
    (as Transit's survey lists them) sends that run in one tar, and the rest of the run are answered from it. A run
    that fails is copied file by file instead, so each file's own failure is what Transit hears."""

    def __init__(self, vfs, source_root, target_root, files):
        self.vfs = vfs
        self.source_root, self.target_root = source_root, target_root
        self.rels = [rel for rel, _size in files]
        self.sizes = dict(files)
        self.index = {self._pair(rel): i for i, rel in enumerate(self.rels)}
        self.sent = {}                    # rel -> True (it went with its folder) / None (copy it on its own)
        self.tars = 0                     # how many runs went in one tar (for the log and the tests)

    def _join(self, root, rel):
        return root.rstrip("/") + "/" + rel

    def _pair(self, rel):
        return (self._join(self.source_root, rel).rstrip("/"), self._join(self.target_root, rel).rstrip("/"))

    def take(self, source, target):
        """True / False when this is one of the batch's files (sent with its folder), None when it isn't."""
        at = self.index.get((source.rstrip("/"), target.rstrip("/")))
        if at is None:
            return None
        rel = self.rels[at]
        if rel not in self.sent:
            self._send_from(at)
        if self.sent.get(rel):
            return True
        return self.vfs._copy_one(source, target)

    def _send_from(self, at):
        folder = self.rels[at].rpartition("/")[0]
        run, size = [], 0
        for rel in self.rels[at:]:
            if rel.rpartition("/")[0] != folder or rel in self.sent or len(run) >= BATCH_FILES:
                break
            run.append(rel)
            size += self.sizes.get(rel, 0)
            if size >= BATCH_BYTES:
                break
        ok = len(run) > 1 and self.vfs.copy_files(self.source_root, self.target_root, run)
        self.tars += 1 if ok else 0
        for rel in run:
            self.sent[rel] = True if ok else None
        if len(run) > 1 and not ok:
            log.warning("transit: copying %d files of %s together failed; one at a time instead",
                        len(run), folder or "the top folder")


def module(vfs, translate):
    """The xbmcvfs module over `vfs`."""
    xbmcvfs = types.ModuleType("xbmcvfs")
    xbmcvfs.translatePath = translate
    xbmcvfs.exists = vfs.exists
    xbmcvfs.listdir = vfs.listdir
    xbmcvfs.copy = vfs.copy
    xbmcvfs.delete = vfs.delete
    xbmcvfs.rename = vfs.rename
    xbmcvfs.mkdir = lambda path: vfs.mkdir(path)
    xbmcvfs.mkdirs = lambda path: vfs.mkdir(path, parents=True)
    xbmcvfs.rmdir = lambda path, force=False: vfs.rmdir(path)

    class Stat:
        def __init__(self, path):
            self._size, self._mtime = vfs.stat(path)

        def st_size(self):
            return self._size

        def st_mtime(self):
            return self._mtime

    class File:
        """Kodi's xbmcvfs.File: read whole (a remote file is fetched when opened), or written and sent on close."""

        def __init__(self, path, mode="r"):
            self._path, self._writing = path, "w" in mode
            self._data = b"" if self._writing else vfs.read(path)
            self._at = 0

        def read(self, count=-1):
            return self.readBytes(count).decode("utf-8", "replace")

        def readBytes(self, count=-1):  # noqa: N802 - Kodi's name
            end = len(self._data) if count is None or count < 0 else self._at + count
            chunk = self._data[self._at:end]
            self._at += len(chunk)
            return chunk

        def write(self, data):
            self._data += data.encode("utf-8") if isinstance(data, str) else bytes(data)
            return True

        def size(self):
            return len(self._data)

        def seek(self, offset, whence=0):
            self._at = max(0, offset if whence == 0 else self._at + offset if whence == 1 else len(self._data) + offset)
            return self._at

        def close(self):
            if self._writing:
                vfs.write(self._path, self._data)
                self._writing = False

    xbmcvfs.Stat, xbmcvfs.File = Stat, File
    return xbmcvfs
