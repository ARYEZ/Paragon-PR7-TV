"""The app's side of Paragon Home (pr7tv/paragonhome): on the master box, the owner's smart-home add-on runs in its own
process (paragonhome.runner) and asks the app, over the bridge, what only the television knows and to do what only
it can. This answers it the way Kodi and Paragon TV did:

- Paragon TV's home-window properties: PTV.Remote.Channel (the channel while the television is on, "" when off),
  PTV.Browsing (the episode browser or file browser up), PTV.NowPlaying.Landscape (App.now_playing_art);
- the "what's on every channel" file, DATA/webremote_now.json every 10 s (engine/snapshot.py, Paragon TV's
  WebRemoteSnapshot);
- JSON-RPC: Input.* as the remote's keys, Player.GetActivePlayers / GetProperties / PlayPause / Stop,
  Application.GetProperties / SetVolume / SetMute (Kodi's volume: a percentage over 60 dB, as Kodi maps it);
- builtins: Action(pageup / pagedown / numberN / select / ...) as keys, SetVolume, Reboot / Powerdown (the box),
  ReloadSkin (nothing to reload), library and renamer jobs (with the television off);
- the player's state and its events (started / paused / resumed / stopped) for Paragon Home's playback lighting;
- notifications as Kodi's toasts.

Not answered (raise, so Paragon Home reports it): seeking and skipping within a live channel, other JSON-RPC.
Everything runs on the app's (Qt) thread: Link.tick() from the app's timer serves the bridge's queue.
"""

import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

from PySide6.QtCore import QObject, Qt, Signal

from ..engine import snapshot
from ..engine.music import AUDIO_EXTS
from ..paragonhome import ADDON, HOME_ID
from ..paragonhome.bridge import KeyGaps, Server
from .progress import Progress

log = logging.getLogger("pr7tv.paragonhome")

RESTART_AFTER = 30.0          # seconds before a Paragon Home that stopped is started again

INPUT_KEYS = {"Input.Up": Qt.Key.Key_Up, "Input.Down": Qt.Key.Key_Down, "Input.Left": Qt.Key.Key_Left,
              "Input.Right": Qt.Key.Key_Right, "Input.Select": Qt.Key.Key_Return,
              "Input.Back": Qt.Key.Key_Backspace, "Input.Info": Qt.Key.Key_I, "Input.ContextMenu": Qt.Key.Key_C}
ACTION_KEYS = {"pageup": Qt.Key.Key_PageUp, "pagedown": Qt.Key.Key_PageDown, "select": Qt.Key.Key_Return,
               "up": Qt.Key.Key_Up, "down": Qt.Key.Key_Down, "left": Qt.Key.Key_Left, "right": Qt.Key.Key_Right,
               "back": Qt.Key.Key_Backspace, "previousmenu": Qt.Key.Key_Escape, "info": Qt.Key.Key_I,
               "contextmenu": Qt.Key.Key_C, "playpause": Qt.Key.Key_P, "pause": Qt.Key.Key_P, "stop": Qt.Key.Key_X}
RENAMERS = {"nfo_renamer_bumpers.py": "NFOBumpers", "nfo_renamer_movies.py": "NFOMovies",
            "nfo_renamer_television.py": "NFOTelevision"}
VOLUME_RANGE_DB = 60.0        # Kodi: a percentage maps linearly onto -60..0 dB


def kodi_volume_to_mpv(percent):
    """Kodi's volume (0-100, linear over 60 dB) as mpv's (0-100, cubic): the same loudness."""
    percent = max(0.0, min(100.0, float(percent)))
    if percent <= 0:
        return 0.0
    gain = 10 ** (-VOLUME_RANGE_DB * (1 - percent / 100.0) / 20.0)
    return 100.0 * gain ** (1.0 / 3.0)


def configured(storage):
    """Paragon Home has been set up on this box (its settings carried over from the box it ran on)."""
    return os.path.isfile(os.path.join(storage, ".kodi", "userdata", "addon_data", HOME_ID, "settings.xml"))


def _off_marker(storage):
    return os.path.join(storage, ".kodi", "userdata", "addon_data", HOME_ID, "pr7tv-off")


def switched_off(storage):
    """Paragon Add-ons' Paragon Home switch is off on this box (the owner, 2026-12-13: a box can be kept from
    running Paragon Home at all). Its settings stay as they were."""
    return os.path.exists(_off_marker(storage))


def switch(storage, on):
    marker = _off_marker(storage)
    if on:
        if os.path.exists(marker):
            os.remove(marker)
    else:
        os.makedirs(os.path.dirname(marker), exist_ok=True)
        open(marker, "w").close()


class _Waker(QObject):
    """Emitted from the bridge's thread; its slot runs on the app's (a queued connection): Paragon Home's questions
    are answered as they come, not on the next turn of the app's 200 ms timer."""
    wake = Signal()


class Link:
    def __init__(self, app, storage="/storage", socket_path=None, spawn=True):
        self.app = app
        self.storage = storage
        directory = "/run" if os.access("/run", os.W_OK) else tempfile.gettempdir()
        self.socket_path = socket_path or os.path.join(directory, "pr7tv-paragonhome.sock")
        self.waker = _Waker()
        self.waker.wake.connect(self._serve_now, Qt.ConnectionType.QueuedConnection)
        self.server = Server(self.socket_path, self.handle, dialog_handler=self.dialog, wake=self.waker.wake.emit)
        self.process = None
        self.panel = None             # Paragon Home's control panel (its default.py), while it's open
        self.picking = None           # the setting a settings window's Choose... is writing (App.settings_action)
        self.waiting = None           # (flow, reply, cancelled): a dialog of the panel's, up on the television
        self.progress_ids = {}        # the panel's DialogProgress ids: "modal" / "bg"
        self.stopped_at = None
        self.spawn = spawn
        self.snapshot_at = 0.0
        self.snapshotting = None      # the thread writing webremote_now.json, while it runs
        self.key_gaps = KeyGaps("PR7-TV")
        self.playing = None           # (file, paused) last told to Paragon Home
        if spawn:
            self.start_process()

    # -- the process ---------------------------------------------------------------------------------------------

    def start_process(self):
        command = [sys.executable, "-m", "pr7tv.paragonhome.runner", "--socket", self.socket_path,
                   "--storage", self.storage, "--ptv-data", self.app.station.data_dir]
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        env = dict(os.environ, PYTHONPATH=root + os.pathsep + os.environ.get("PYTHONPATH", ""))
        self.process = subprocess.Popen(command, env=env)
        log.info("Paragon Home started (%s)", ADDON)

    def open_panel(self, arguments=()):
        """The home screen's Paragon Home: its control panel, as Kodi's RunAddon(script.paragon.home) opened it (its
        default.py, with no arguments), in a process of its own, its dialogs drawn by the app. With arguments, as
        RunScript(script.paragon.home,<arguments>): the sidebar's "Paragon Home" is action=speeddial. False when one
        is already running."""
        if self.panel is not None and self.panel.poll() is None:
            return False
        command = [sys.executable, "-m", "pr7tv.paragonhome.runner", "--socket", self.socket_path,
                   "--storage", self.storage, "--ptv-data", self.app.station.data_dir, "--script", "default.py",
                   "--", *arguments]
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        env = dict(os.environ, PYTHONPATH=root + os.pathsep + os.environ.get("PYTHONPATH", ""))
        self.panel = subprocess.Popen(command, env=env)
        log.info("Paragon Home's %s opened", " ".join(arguments) or "control panel")
        return True

    def dialog(self, request, reply):
        """One of the panel's dialogs (bridge "dialog"), shown with the app's own; reply(answer) once answered."""
        kind = request.get("kind")
        heading = str(request.get("heading") or "")
        if kind == "select":
            preselect = int(request.get("preselect", -1))
            asked, cancelled = ("select", heading, list(request.get("labels") or []),
                                (preselect,) if preselect >= 0 else ()), -1
        elif kind == "multiselect":
            asked, cancelled = ("multiselect", heading, list(request.get("labels") or []),
                                list(request.get("preselect") or [])), None
        elif kind in ("yesno", "ok"):
            asked, cancelled = (kind, heading, str(request.get("text") or ""),
                                str(request.get("yeslabel") or ""), str(request.get("nolabel") or "")), \
                kind == "ok"
        elif kind == "keyboard":
            asked, cancelled = ("keyboard", heading, str(request.get("text") or ""),
                                bool(request.get("hidden"))), None
        elif kind == "settings":
            # Addon.openSettings(): Kodi's add-on settings dialog; answered once it closes
            if self.app.settings_window is not None or not self.app.open_addon_settings(
                    str(request.get("addon") or ""), done=lambda saved: reply(saved is not None)):
                reply(False)
            return
        else:
            reply(error="no %s dialog here" % kind)
            return
        if self.app.flow is not None or self.app.dialog is not None:
            reply(cancelled)              # something else is asking: as if cancelled
            return

        def flow():
            answer = yield asked
            self.waiting = None
            reply(answer)

        running = flow()
        self.waiting = (running, reply, cancelled)
        self.app.off_dialog = True        # its end isn't the speed dial's
        self.app.start_flow(running)

    def progress(self, request):
        """The panel's progress dialogs (bridge "progress"): create / update / close / state."""
        key, action = request.get("id"), request.get("action")
        kind = request.get("kind") or self.progress_ids.get(key, "modal")
        app = self.app
        text, heading = request.get("text"), request.get("heading")
        percent = request.get("percent")
        if kind == "bg" and action in ("create", "close"):
            log.info("progress bar %s %s %s", action, key, text or heading or "")
        if action == "create":
            self.progress_ids[key] = kind
            if kind == "bg":
                app.progress_bar.create(key, heading or "", text or "")
            else:
                app.progress = Progress(heading or "", text or "")
                app.progress.key = key
        elif action == "update":
            if kind == "bg":
                app.progress_bar.update(key, percent, text, heading)
            elif app.progress is not None and getattr(app.progress, "key", None) == key:
                app.progress.update(percent, text, heading)
        elif action == "close":
            self.progress_ids.pop(key, None)
            if kind == "bg":
                app.progress_bar.close(key)
            elif app.progress is not None and getattr(app.progress, "key", None) == key:
                app.progress = None
        canceled = kind != "bg" and app.progress is not None and getattr(app.progress, "key", None) == key \
            and app.progress.canceled
        return {"canceled": bool(canceled)}

    def _read_back_pick(self):
        """A settings window's Choose... (a scene for playback lighting) has ended: the value it wrote to Paragon
        Home's settings shown in the window that's still open, so OK doesn't put the old one back."""
        setting, self.picking = self.picking, None
        window = getattr(self.app, "settings_window", None)
        if not setting or window is None or getattr(window, "addon", None) != HOME_ID:
            return
        from ..paragonhome.kodi import read_settings
        value = read_settings(os.path.join(self.storage, ".kodi", "userdata", "addon_data", HOME_ID,
                                           "settings.xml")).get(setting)
        if value is not None and setting in window.values:
            window.values[setting] = value

    def _panel_closed(self):
        """The panel has ended (or been ended): its dialogs and progress go with it."""
        if self.waiting is not None:
            _flow, reply, cancelled = self.waiting
            self.waiting = None
            reply(cancelled)
        for key, kind in list(self.progress_ids.items()):
            if kind == "bg":
                self.app.progress_bar.close(key)
        if getattr(self.app, "progress", None) is not None:
            self.app.progress = None
        self.progress_ids.clear()

    def stop(self):
        if self.panel is not None and self.panel.poll() is None:
            self.panel.terminate()
        self._panel_closed()
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.process = None
        self.server.close()

    def _serve_now(self):
        self.server.serve_pending()

    def tick(self):
        """From the app's timer: answer Paragon Home, tell it about playback, keep it and the snapshot going."""
        self.server.serve_pending()
        if self.waiting is not None and self.app.flow is not self.waiting[0]:
            # the dialog was taken down without an answer (the television came on): as if cancelled
            _flow, reply, cancelled = self.waiting
            self.waiting = None
            reply(cancelled)
        if self.panel is not None and self.panel.poll() is not None:
            self.panel = None
            self._panel_closed()
            self._read_back_pick()
        self._playback_events()
        now = time.time()
        tv = self.app.station.tv
        if (tv is not None and not tv.stopped and now - self.snapshot_at >= snapshot.WEB_REMOTE_EVERY
                and not (self.snapshotting and self.snapshotting.is_alive())):
            # on a thread of its own: walking every channel's playlist held up the screen (the owner, 2026-12-10)
            self.snapshot_at = now
            self.snapshotting = threading.Thread(target=snapshot.write, args=(tv, self.app.station.data_dir, now),
                                                 name="web remote snapshot", daemon=True)
            self.snapshotting.start()
        if self.spawn and self.process is not None and self.process.poll() is not None:
            if self.stopped_at is None:
                self.stopped_at = now
                log.error("Paragon Home stopped (exit %s); starting it again in %d s",
                          self.process.returncode, RESTART_AFTER)
            elif now - self.stopped_at >= RESTART_AFTER:
                self.stopped_at = None
                self.start_process()

    def _playback_events(self):
        player = self.app.player
        state = (player.path, bool(player.is_paused())) if player.path else None
        before, self.playing = self.playing, state
        if state == before:
            return
        if state is None:
            what = "stopped"
        elif before is None or before[0] != state[0]:
            what = "started"
        else:
            what = "paused" if state[1] else "resumed"
        self.server.send_event({"event": "playback", "what": what})

    # -- what Paragon Home asks ----------------------------------------------------------------------------------

    def handle(self, request):
        op = request.get("op")
        if op == "rpc":
            return self.rpc(request.get("method") or "", request.get("params") or {})
        if op == "builtin":
            return self.builtin(request.get("command") or "")
        if op == "property":
            return self.property(request.get("name") or "")
        if op == "cond":
            return self.cond(request.get("condition") or "")
        if op == "infolabel":
            return ""
        if op == "window":
            if request.get("which") == "dialog":
                return 9999
            return 12005 if self._on() else 10000      # fullscreenvideo / home
        if op == "player":
            return self.player(request.get("what"))
        if op == "progress":
            return self.progress(request)
        if op == "notify":
            self.app.notify(str(request.get("message") or ""), seconds=float(request.get("seconds") or 5),
                            heading=str(request.get("heading") or "Paragon Home"))
            return None
        raise ValueError("unknown request %r" % op)

    def _on(self):
        tv = self.app.station.tv
        return tv is not None and not tv.stopped

    def _key(self, key, text=""):
        self.app.key(key, text)

    def property(self, name):
        if name == "PTV.Remote.Channel":
            return str(self.app.station.tv.current) if self._on() else ""
        if name == "PTV.Browsing":
            return "true" if (self.app.episodes or self.app.browser) else ""
        if name == "PTV.NowPlaying.Landscape":
            return self.app.now_playing_art() if self._on() and self.app.state is not None else ""
        return ""

    def cond(self, condition):
        if condition == "VideoPlayer.IsFullscreen":
            app = self.app
            return self._on() and not (app.dialog or app.browser or app.episodes or app.guide and app.guide.open
                                       or app.sidebar and app.sidebar.open or app.speed_dial and app.speed_dial.open)
        return False

    def player(self, what):
        player, tv = self.app.player, self.app.station.tv
        playing = player.path is not None
        song = playing and os.path.splitext(player.path)[1].lower() in AUDIO_EXTS
        if what == "isPlaying":
            return playing
        if what == "isPlayingVideo":
            return playing and not song         # a music channel's song is audio, as Kodi tells them apart
        if what == "isPlayingAudio":
            return song
        if not playing:
            return None
        if what == "getPlayingFile":
            return player.path
        if what == "getTime":
            return player.position() or 0.0
        item = self._item()
        if what == "title":
            return (item.title if item else "") or os.path.basename(player.path)
        if what == "getTotalTime":
            return float(item.duration) if item else 0.0
        raise ValueError("unknown player question %r" % what)

    def _item(self):
        tv = self.app.station.tv
        if not self._on() or tv.on_demand or not tv.current:
            return None
        return tv.channels[tv.current - 1].playlist.item(tv.playing_index)

    def rpc(self, method, params):
        app, player = self.app, self.app.player
        if method in INPUT_KEYS:
            self.key_gaps.note()
            self._key(INPUT_KEYS[method])
            return "OK"
        if method == "Input.Home":
            if self._on():
                app.station.turn_off()          # Kodi's Home: back to the home screen
            return "OK"
        if method == "Input.ShowOSD":
            if self._on():
                app.sidebar_action("settings")   # Paragon TV's OSD is the Playback panel
            return "OK"
        if method == "Input.ShowCodec":
            if self._on():
                app.sidebar_action("codecinfo")
            return "OK"
        if method == "Input.SendText":
            for character in str(params.get("text", "")):
                if character.isdigit():
                    self._key(getattr(Qt.Key, "Key_%s" % character), character)
            if params.get("done"):
                self._key(Qt.Key.Key_Return)
            return "OK"
        if method == "Player.GetActivePlayers":
            return [{"playerid": 1, "type": "video"}] if player.path else []
        if method == "Player.GetProperties":
            return self._player_properties(params.get("properties") or [])
        if method == "Player.PlayPause":
            if not player.path:
                raise ValueError("nothing is playing")
            self._key(Qt.Key.Key_P)
            return {"speed": 0 if player.is_paused() else 1}
        if method == "Player.Stop":
            self._key(Qt.Key.Key_X)
            return "OK"
        # The web remote's Next / Previous, Fast forward / Rewind and position slider (2027-01-02: "isn't available
        # on PR7-TV"), as Paragon TV treats a channel: Next / Previous are channel up / down (its Page Up / Down),
        # Rewind is its Left (back by the "Seek backward" setting), Fast forward its Right ("Cannot skip forward on
        # live TV"); the slider goes anywhere in a show from On Demand or the speed dial, and only back on a channel.
        if method == "Player.GoTo":
            if not self._on():
                raise ValueError("nothing is playing")
            to = str(params.get("to") or "")
            if to not in ("next", "previous"):
                raise ValueError("Player.GoTo %s isn't available on PR7-TV" % to)
            self._key(Qt.Key.Key_PageUp if to == "next" else Qt.Key.Key_PageDown)
            return "OK"
        if method == "Player.SetSpeed":
            if not player.path:
                raise ValueError("nothing is playing")
            speed = params.get("speed")
            if speed in ("decrement",) or (isinstance(speed, (int, float)) and speed < 0):
                from .app import seek_backward
                player.seek_by(seek_backward(app.station.config))
            elif speed in ("increment",) or (isinstance(speed, (int, float)) and speed > 1):
                app.notify("Cannot skip forward on live TV", seconds=3.0)
            return {"speed": 0 if player.is_paused() else 1}
        if method == "Player.Seek":
            return self._seek(params.get("value"))
        if method == "Application.GetProperties":
            return {"volume": int(round(getattr(player, "kodi_volume", 100))), "muted": bool(app.muted)}
        if method == "Application.SetVolume":
            volume = self._set_volume(params.get("volume"))
            return int(round(volume))
        if method == "Application.SetMute":
            mute = params.get("mute")
            app.set_muted((not app.muted) if mute == "toggle" else bool(mute))
            return app.muted
        raise ValueError("%s isn't available on PR7-TV" % method)

    def _seek(self, value):
        player, tv = self.app.player, self.app.station.tv
        if not player.path:
            raise ValueError("nothing is playing")
        if isinstance(value, dict):
            value = value.get("percentage", value.get("percent"))
        try:
            percent = max(0.0, min(100.0, float(value)))
        except (TypeError, ValueError):
            raise ValueError("Player.Seek %r isn't available on PR7-TV" % (value,))
        total = (player.duration() if hasattr(player, "duration") else None) or \
            (float(self._item().duration) if self._item() else 0.0)
        if not total:
            raise ValueError("how long this is isn't known")
        now = player.position() or 0.0
        target = total * percent / 100.0
        if target > now and not (tv is not None and tv.on_demand):
            self.app.notify("Cannot skip forward on live TV", seconds=3.0)
            raise ValueError("Cannot skip forward on live TV")
        seek_by = getattr(player, "seek_by", None)
        if seek_by is None:
            raise ValueError("this player can't seek")
        seek_by(target - now)
        return {"percentage": percent}

    def _player_properties(self, wanted):
        player = self.app.player
        position = player.position() or 0.0
        item = self._item()
        total = float(item.duration) if item else 0.0

        def clock(seconds):
            seconds = max(0.0, seconds)
            return {"hours": int(seconds // 3600), "minutes": int(seconds // 60 % 60), "seconds": int(seconds % 60),
                    "milliseconds": int(seconds * 1000 % 1000)}

        found = {"speed": 0 if player.is_paused() else 1, "time": clock(position), "totaltime": clock(total),
                 "percentage": 100.0 * position / total if total else 0.0}
        return {name: found[name] for name in wanted if name in found}

    def _set_volume(self, volume, bar=True):
        """Application.SetVolume / the SetVolume builtin, as Kodi 17: increment / decrement are its volume
        keys (one step, unmuted, the bar); a number is set as it is (the builtin keeps fractions: Paragon Home's
        quiet level of -39.3 dB is 34.5%), with the bar if it changed (JSON-RPC always, the builtin when
        asked with showvolumebar)."""
        app = self.app
        if volume in ("increment", "decrement"):
            app.step_volume(1 if volume == "increment" else -1)
            return int(round(getattr(app.player, "kodi_volume", 100)))
        return app.set_volume(float(volume), bar=bar)

    def builtin(self, command):
        name, _, arguments = command.partition("(")
        name = name.strip().lower()
        arguments = arguments.rstrip(")").strip()
        if name == "action":
            action = arguments.split(",")[0].strip().lower()
            digit = re.fullmatch(r"number(\d)", action)
            if digit:
                self._key(getattr(Qt.Key, "Key_%s" % digit.group(1)), digit.group(1))
            elif action in ACTION_KEYS:
                self._key(ACTION_KEYS[action])
            else:
                raise ValueError("Action(%s) isn't available on PR7-TV" % action)
            return "OK"
        if name == "setvolume":
            parts = [part.strip() for part in arguments.split(",")]
            # Kodi compares the second word with "showVolumeBar", ignoring case
            return self._set_volume(parts[0], bar=len(parts) > 1 and parts[1].lower() == "showvolumebar")
        if name in ("reboot", "restartapp", "powerdown", "shutdown"):
            if not self.app._standalone():
                raise ValueError("only on a PR7-TV box")
            subprocess.Popen(["systemctl", "reboot" if name in ("reboot", "restartapp") else "poweroff"])
            return "OK"
        if name == "reloadskin":
            return "OK"
        if name in ("updatelibrary", "cleanlibrary"):
            return self._job(lambda: self.app.station.scan(("video",)))
        if name in ("runscript", "runaddon") and arguments.split(",")[0].strip() == "script.paragontv":
            # Paragon Home's "Start Paragon TV": the television on, as from the home screen
            if not self._on():
                self.app.turn_on()
            return "OK"
        if name == "runscript":
            script = os.path.basename(arguments.split(",")[0].strip())
            if script in RENAMERS:
                return self._job(lambda: self.app.station.maintenance((RENAMERS[script],),
                                                                      notify=lambda *a, **k: None))
            if script == "ptv_push_to_satellites.py":
                return self._job(lambda: self.app.station.push_to_satellites())
            if script == "ptv_satellite_alignment.py":
                from ..engine import satellites
                notes = self.app.notes_from_thread
                return self._job(lambda: satellites.align(self.app.station.config, notify=notes.append))
            raise ValueError("%s isn't available on PR7-TV" % script)
        raise ValueError("%s isn't available on PR7-TV" % command)

    def _job(self, work):
        if self._on():
            raise ValueError("Stop Paragon TV first")
        threading.Thread(target=work, name="paragon home job", daemon=True).start()
        return "OK"
