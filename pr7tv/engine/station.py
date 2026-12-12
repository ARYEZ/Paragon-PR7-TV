"""The station: library, channels, television and day plan together. Still no screen.

Owns one data folder laid out like Paragon TV's (settings2.xml, settings.xml,
cache/channel_N.m3u, cache/history/...; a box's own folder can be copied in
as it is) plus PR7-TV's own pr7tv.json saying where the media is:

    {"video": [{"local": "/mnt/pr7tv/TELEVISION",
                "recorded": "nfs://10.0.0.39/mnt/user/TELEVISION"}, ...],
     "music": [{"local": "/mnt/pr7tv/AUDIO", "recorded": "nfs://10.0.0.39/mnt/user/AUDIO"}]}

"recorded" is the address Paragon TV knew the files by, so channels and
history carry over. The scanned library is kept in library.json, so start-up
doesn't walk the server; maintenance scans again.

The scheduler's steps are carried out here, without restarting or killing
anything: a shutdown turns the television off (but not while it's still
starting up or rebuilding, as Paragon TV 2.5.55), a startup turns it on
(rebuilding when maintenance asked for it) and tunes straight to the
channel, maintenance scans the library again and asks for the rebuild.
"""

import dataclasses
import json
import logging
import os
import threading
import time as _time

from .builder import ChannelBuilder, kodi_userdata
from .config import PtvConfig
from .library import Library, LibraryItem
from . import renamers, satellites
from .lineup import Lineup
from .music import scan_music
from .nfo import Mount, scan
from .schedule import Scheduler
from .tv import Television

log = logging.getLogger("pr7tv.station")

NOT_PORTED_TASKS = ("OrganizeChannels", "ReloadConfig")


# library.json's layout: 2 = episodes' show titles from tvshow.nfo and their aired dates (0.0.16). An older
# file is read again from the shares rather than used.
LIBRARY_VERSION = 3        # 3: H.265 files left out (read again)


def load_library(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if data.get("version") != LIBRARY_VERSION:
        log.info("library: %s is from an older PR7-TV - it will be read again", path)
        return None
    items = []
    for row in data.get("items", []):
        row["genres"] = tuple(row.get("genres", ()))
        items.append(LibraryItem(**row))
    return Library(items)


def save_library(path, library):
    rows = [dataclasses.asdict(item) for item in library.items]
    with open(path + ".new", "w", encoding="utf-8") as handle:
        json.dump({"version": LIBRARY_VERSION, "items": rows}, handle)
    os.replace(path + ".new", path)


class Station:
    def __init__(self, data_dir, player, clock=_time.time, rng=None):
        import random
        self.data_dir = data_dir
        self.player = player
        self.clock = clock
        self.rng = rng or random.Random()
        self.config = PtvConfig.from_folder(data_dir)
        self.sources = self._sources()
        self.remote_paths = self._remote_paths()
        self.library = load_library(self._library_path()) or Library([])
        self._library_mtime = self._library_changed_at()
        # type 0 channels' playlists are in Kodi's userdata (special://profile/playlists/video), not in Paragon TV's
        # folder: looked for there until 0.0.82, so those channels were never built (the owner's 46-48, 2026-12-12)
        self.builder = ChannelBuilder(self.config, self.library, data_dir, rng=self.rng,
                                      kodi_profile=kodi_userdata(data_dir))
        self.scheduler = Scheduler(self.config, master_preset=satellites.master_preset_reader(
            self.config, self.remote_paths.get("master")))
        self.tv = None
        self.busy = threading.Lock()

    def _library_path(self):
        return os.path.join(self.data_dir, "library.json")

    def _library_changed_at(self):
        try:
            return os.stat(self._library_path()).st_mtime_ns
        except OSError:
            return None

    def reload_library(self):
        """A satellite: the master's library list, pushed in its Phase 5, taken once it has come (the owner's
        choice, 2026-12-08: the browse screens the same in every room). True if it was."""
        changed_at = self._library_changed_at()
        if changed_at is None or changed_at == self._library_mtime or self.busy.locked():
            return False
        loaded = load_library(self._library_path())
        self._library_mtime = changed_at
        if loaded is None:
            return False
        self.library.items[:] = loaded.items
        log.info("library: %d items from library.json (the master's)", len(loaded.items))
        return True

    def _sources(self):
        try:
            with open(os.path.join(self.data_dir, "pr7tv.json"), encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            data = {}
        return {kind: [Mount(m["local"], m["recorded"]) for m in data.get(kind, [])] for kind in ("video", "music")}

    def _remote_paths(self):
        """pr7tv.json's "satellites" / "master" places (satellites.py), if it says."""
        try:
            with open(os.path.join(self.data_dir, "pr7tv.json"), encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return {}
        return {key: data[key] for key in ("satellites", "master") if isinstance(data.get(key), dict)}

    def artwork_settings(self):
        """pr7tv.json's "artwork" block: {"fanarttv_key", "tmdb_key", "fanart": true / false}, if it says."""
        try:
            with open(os.path.join(self.data_dir, "pr7tv.json"), encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return {}
        block = data.get("artwork")
        return block if isinstance(block, dict) else {}

    def push_to_satellites(self, notify=lambda message, heading="PTV Push": None):
        """The master's Phase 5 push (ptv_push_to_satellites.py)."""
        return satellites.push(self.config, self.data_dir, self.remote_paths.get("satellites"), notify=notify)

    @property
    def on(self):
        return self.tv is not None and not self.tv.stopped

    # -- library ----------------------------------------------------------------------

    def scan(self, kinds=("video", "music")):
        """Read the library from the media again (maintenance's Update Video / Music Library). kinds: the
        shares to read ("video", "music"); the others keep what the library had from them.

        A share that can't be read (not mounted, the server down) keeps what the library had from it,
        rather than losing it: in Paragon TV, Kodi's Clean Library dropped such shows, and the next
        rebuild left their channels empty until a rescan. Items it had are skipped while the share is
        away and play again when it's back. If a share reads but some of it couldn't be (it went away
        mid-scan), what was found is added to what it had. A share that reads cleanly is taken as it
        is, so deleted or moved shows go."""
        previous = list(self.library.items)
        items = []
        for kind, scanner in (("video", scan), ("music", scan_music)):
            for mount in self.sources[kind]:
                if kind in kinds:
                    log.info("library: reading %s", mount.local)
                    items.extend(self._scan_mount(mount, scanner, previous))
                else:
                    prefix = mount.recorded.rstrip("/") + "/"
                    items.extend(item for item in previous if item.file.startswith(prefix))
        self.library.items[:] = items
        save_library(self._library_path(), self.library)
        self._library_mtime = self._library_changed_at()
        log.info("library: %d items", len(items))
        return len(items)

    @staticmethod
    def _scan_mount(mount, scanner, previous):
        prefix = mount.recorded.rstrip("/") + "/"
        had = [item for item in previous if item.file.startswith(prefix)]
        try:
            readable = bool(os.listdir(mount.local))   # an empty folder: the share isn't mounted there
        except OSError:
            readable = False
        if not readable:
            if had:
                log.warning("library: %s can't be read - keeping its %d items", mount.local, len(had))
            return had
        errors = []
        found = scanner(mount, errors)
        if not errors:
            return found
        seen = {item.file for item in found}
        kept = [item for item in had if item.file not in seen]
        log.warning("library: %d parts of %s couldn't be read (%s) - kept %d items it had there",
                    len(errors), mount.local, errors[0], len(kept))
        return found + kept

    # -- on and off ---------------------------------------------------------------------------

    def turn_on(self, rebuild=False):
        """Start the television: the line-up (rebuilding what's due), then the channel it was on."""
        with self.busy:
            if self.on:
                return True
            self.config.reload()               # as Paragon TV, whose start read its settings afresh
            if rebuild:
                self.config.set_addon("ForceChannelReset", "true")
            force_reset = self.config.get("ForceChannelReset") == "true"
            started = self.clock()
            channels = Lineup(self.config, self.builder, clock=self.clock, rng=self.rng).setup(started)
            if not any(channel.isValid for channel in channels):
                log.error("no channel can be shown")
                return False
            self.tv = Television(channels, self.player, self.config, clock=self.clock)
            self.tv.start(started, force_reset)
            return True

    def turn_off(self):
        """Stop the television and save where every channel is. Not while it's still starting up."""
        if not self.busy.acquire(blocking=False):
            log.warning("still starting up (rebuilding?) - leaving it on")
            return False
        try:
            if self.on:
                self.tv.stop()
            return True
        finally:
            self.busy.release()

    # -- the day plan ----------------------------------------------------------------------------

    def tick(self):
        """Every 10 s: whatever the scheduler says is due. The steps done."""
        done = []
        for step in self.scheduler.due(_datetime(self.clock())):
            self.do(step)
            done.append(step)
            if step.kind == "maintenance":
                for late in self.scheduler.maintenance_done(_datetime(self.clock())):
                    self.do(late)
                    done.append(late)
        return done

    def do(self, step):
        if step.kind == "shutdown":
            self.turn_off()
        elif step.kind == "maintenance":
            self.maintenance(step.tasks)
        elif step.kind == "push":
            if step.push:
                self.push_to_satellites()
        elif step.kind == "startup":
            self.startup(step)

    def local_path(self, recorded):
        """A Kodi address (nfs://...) as the folder or file on this machine's mounts, or None."""
        wanted = recorded.rstrip("/")
        for mounts in self.sources.values():
            for mount in mounts:
                prefix = mount.recorded.rstrip("/")
                if wanted == prefix:
                    return mount.local
                if wanted.startswith(prefix + "/"):
                    return os.path.join(mount.local, *wanted[len(prefix) + 1:].split("/"))
        return None

    def maintenance(self, tasks, notify=lambda message, heading="PTV Scheduler", seconds=5.0: None):
        """ptv_preset_timer's execute_phase1_maintenance: its tasks in its order, with its notifications
        (notify(message): Paragon TV's "PTV Scheduler" toasts). Kodi's Update Library is the scan of that
        kind's shares (which also drops what's gone: Kodi's Clean Library, which only ran after an update)."""
        completed = []
        for task, message in (("NFOBumpers", "Renaming Bumper files..."), ("NFOMovies", "Renaming Movie files..."),
                              ("NFOTelevision", "Renaming TV Show files...")):
            if task in tasks:
                notify(message)
                toast = renamers.run(task, self.config, self.local_path)
                if toast:
                    notify(toast, heading="NFO Renamer", seconds=3.0)   # the script's --silent toast
                    # Paragon TV counted it once the script had run, whatever it reported
                    completed.append({"NFOBumpers": "Bumpers Renamed", "NFOMovies": "Movies Renamed",
                                      "NFOTelevision": "TV Shows Renamed"}[task])
        for kind, update, clean in (("video", "VideoLibrary", "CleanVideo"), ("music", "MusicLibrary", "CleanMusic")):
            if update in tasks:
                notify("Updating %s library..." % kind)
                self.scan((kind,))
                completed.append("%s Library Updated" % kind.title())
                if clean in tasks:
                    notify("Cleaning %s library..." % kind)
                    completed.append("%s Library Cleaned" % kind.title())
        for task, message in (("OrganizeChannels", "Organizing channels..."), ("ReloadConfig", "Reloading configuration...")):
            if task in tasks:
                notify(message)
                log.warning("maintenance: %s not ported yet", task)
        if "ForceReset" in tasks:
            self.config.set_addon("ForceChannelReset", "true")
            completed.append("Channel Reset Flag Set")
            notify("Channel reset scheduled for next startup")
        if completed:
            notify("Maintenance completed: %s" % (", ".join(completed[:3]) + ("..." if len(completed) > 3 else "")))
        self.config.set_addon("LastMaintenanceRun", _time.strftime("%Y-%m-%d %H:%M",
                                                                   _time.localtime(self.clock())))

    def startup(self, step):
        if not self.on and not self.turn_on():
            return
        if step.tune and not step.rebuild:
            try:
                self.tv.tune(int(step.channel.strip()))
            except ValueError:
                log.error("startup: channel %r isn't a number", step.channel)
        if step.volume and hasattr(self.player, "set_volume"):
            try:
                self.player.set_volume(int(step.volume))
            except ValueError:
                pass
        if step.phase == 5:
            self.config.set_addon("ForceChannelReset", "false")


def step_note(step):
    """The toast ptv_preset_timer showed as a phase began ("PTV Preset Timer"), or None."""
    if step.phase == 0:
        return "Phase 1: Shutdown - %s" % step.preset
    if step.kind == "maintenance":
        return "Phase 2: Maintenance - %s" % step.preset
    if step.kind == "push":
        return "Phase 5: Pushing to satellites - %s" % step.preset if step.push else None
    return "Phase %d: %s - %s" % (step.phase + 1, step.name, step.preset)


def _datetime(timestamp):
    from datetime import datetime
    return datetime.fromtimestamp(timestamp)
