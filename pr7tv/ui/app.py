"""PR7-TV's window: the station, the overlay, sidebar, speed dial and guide, the remote's keys. Qt starts here.

    python -m pr7tv --data FOLDER [--windowed]

FOLDER is a Paragon TV data folder (a box's userdata/addon_data/script.paragontv
copied as it is) with pr7tv.json saying where the media is mounted (see
engine/station.py). Until the video engine is chosen the picture is a stand-in
that keeps every channel moving in time (no video, no sound); the overlay,
keys, channels and day plan are the real ones.
"""

import argparse
import collections
import copy
import re
import threading
import logging
import os
import subprocess
import sys
import time

from PySide6.QtCore import QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QKeyEvent
from PySide6.QtQuick import QQuickView

from ..channel99 import hub as channel99_hub
from ..engine.station import Station, step_note
from ..engine.tv import Player
from .episodes import EpisodeBrowser
from .guide import Guide, tune_in_note
from .home import Home
from .fonts import load_font, metrics
from .sidebar import SLIDE_SECONDS, Sidebar
from .confirm import Confirm
from .addonsettings import AddonSettings, Definition, read_strings
from .keyboard import Keyboard
from .paragonaddons import ParagonAddons
from .progress import Background, Progress
from .favorites import Favorites
from .filebrowser import FileBrowser
from .playback import Playback, Store, stream_label
from .select import Select
from .speeddial import SpeedDial, find_show_art, load_overlay
from .state import COMING_UP_CHECK, ScreenState, is_audio
from .videoinfo import VideoInfo

HERE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(HERE, "media") + os.sep
NOTE_SECONDS = 7.0     # Paragon TV's notification time for "Tune in at ..."
SHORT_NOTE_SECONDS = 2.0   # ... and for "Muted", "Blackout Activated" and the like
SIDEBAR_KEYS = (Qt.Key.Key_C, Qt.Key.Key_M, Qt.Key.Key_S, Qt.Key.Key_Menu)   # context menu, M, S
RESTART_CODE = 75        # "start me again" (the standalone box's session: a new version is ready)
BACK_KEYS = (Qt.Key.Key_Escape, Qt.Key.Key_Backspace)
POWER_KEYS = (Qt.Key.Key_PowerOff, Qt.Key.Key_PowerDown, Qt.Key.Key_Sleep, Qt.Key.Key_Suspend, Qt.Key.Key_Standby)
SELECT_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)
# Kodi's volume keys (its keyboard.xml, global: everywhere, whatever is up): a remote's volume buttons, + / -,
# F10 / F9, and Mute / F8. Paragon TV left them to Kodi.
VOLUME_UP_KEYS = (Qt.Key.Key_VolumeUp, Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_F10)
VOLUME_DOWN_KEYS = (Qt.Key.Key_VolumeDown, Qt.Key.Key_Minus, Qt.Key.Key_F9)
MUTE_KEYS = (Qt.Key.Key_VolumeMute, Qt.Key.Key_F8)
VOLUME_STEP = 100.0 / 90   # Kodi 17: one press is 1/90 of the range (VOLUME_CONTROL_STEPS), 0.67 dB
PRESET_NOTICE_AFTER = 30.0  # ptv_preset_timer.py: its notices once Kodi has started (it waited 30 s), 3 s apart
VOLUME_BAR_SECONDS = 1.0   # CGUIDialogVolumeBar's VOLUME_BAR_DISPLAY_TIME, again from each press
VOLUME_REPEAT = 0.11       # a held volume key steps at most this often: the remote's own pace on LibreELEC (its IR
                           # frames, about 9 a second); X repeats a held key 25 times a second, which swept the
                           # 90 steps nearly three times faster (the owner, 2026-12-10: "feels like 25 steps")
START_DB = -27.0           # the volume PR7-TV starts at, every launch (the owner's choice, 2026-12-08); Kodi
                           # kept the last one, PR7-TV started at 0 dB. The day plan's volume steps still apply.
NOT_YET = {}


SEEK_BACKWARD = (-10, -30, -60, -180, -300, -600, -1800)     # Paragon TV's SEEK_BACKWARD, by its "SeekBackward"


def seek_backward(config):
    """Seconds Left skips back (Paragon TV's SeekBackward setting: -30 s unless set)."""
    try:
        return SEEK_BACKWARD[int(config.get("SeekBackward") or 1)]
    except (ValueError, IndexError):
        return SEEK_BACKWARD[1]


class StandInPlayer(Player):
    """Plays nothing, but keeps time like a player: items "end" when their length is up."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.path = None
        self.start = 0.0
        self.since = 0.0
        self.paused_at = None
        self.muted = False
        self.kodi_volume = 100
        self.length_of = lambda path: 0

    def media_info(self):
        return {}                 # no picture, nothing to report

    def apply_settings(self, settings, passthrough):
        self.settings, self.passthrough = dict(settings), passthrough

    def audio_streams(self):
        return []

    def playing_passthrough(self):
        return False

    def set_mute(self, muted):
        self.muted = bool(muted)

    def set_volume(self, volume):
        self.kodi_volume = max(0.0, min(100.0, float(volume)))

    def play(self, path, start=0.0):
        self.path, self.start, self.since, self.paused_at = path, float(start), self.clock(), None

    def stop(self):
        self.path = None

    def pause(self):
        if self.path and self.paused_at is None:
            self.paused_at = self.position()

    def resume(self):
        if self.paused_at is not None:
            self.start, self.since, self.paused_at = self.paused_at, self.clock(), None

    def is_playing(self):
        return self.path is not None

    def is_paused(self):
        return self.paused_at is not None

    def position(self):
        if self.path is None:
            return None
        if self.paused_at is not None:
            return self.paused_at
        return self.start + (self.clock() - self.since)

    def seek_by(self, seconds):
        """Kodi's Seek(seconds): from here, not before the start."""
        if self.path is None:
            return
        at = max(0.0, self.position() + seconds)
        if self.paused_at is not None:
            self.paused_at = at
        else:
            self.start, self.since = at, self.clock()

    def check_end(self):
        length = self.length_of(self.path) if self.path else 0
        if self.path and not self.is_paused() and length and self.position() >= length:
            self.path = None
            if self.on_ended:
                self.on_ended()


class Remote(QObject):
    """The keyboard / remote: Paragon TV's keys."""

    def __init__(self, app):
        super().__init__()
        self.app = app

    def eventFilter(self, obj, event):
        if isinstance(event, QKeyEvent) and event.type() == QKeyEvent.Type.KeyPress:
            return self.app.key(event.key(), event.text(), repeat=event.isAutoRepeat())
        return False


class App:
    def __init__(self, data_dir, windowed=False, clock=time.time, video=False, schedule=True, audio_device=None,
                 restart_when=None, paragon_home=False):
        """video: play with mpv (prepare_qt() must have run before the QGuiApplication); else the
        stand-in, which keeps time with no picture. schedule: carry out the day plan. audio_device: mpv's
        (the standalone box's: pr7tv.system.audio). restart_when: a file (the standalone box's update made
        ready); while it's there, PR7-TV ends with RESTART_CODE as soon as the television is off and nothing
        runs in the background, and the box's session starts the new version, still off. paragon_home: run the
        owner's Paragon Home here (the master box; ui/paragon_home.py)."""
        self.clock = clock
        self._redraw_queued = False
        self._shown = {}              # what each of the screen's properties was last set to (App.show)
        self.schedule = schedule
        self.restart_when = restart_when
        if video:
            from .video import MpvPlayer
            self.player = MpvPlayer(locate=lambda path: self._local_path(path), audio_device=audio_device)
        else:
            self.player = StandInPlayer(clock)
        self.player.set_volume(round(100.0 * (1 + START_DB / 60.0), 6))     # Kodi's percentage over 60 dB: 55%
        self.video = None
        self.shut_down = False
        self.station = Station(data_dir, self.player, clock=clock)
        self.started_at = clock()
        self.state = None
        self.channel99 = None         # channel 99's pages (pr7tv/channel99), for the television that's on
        self.guide = None
        self.sidebar = None
        self.speed_dial = None
        self.after_sidebar = None     # (when, action): what the sidebar was closed with, once it has slid out
        self.dialog = None            # Kodi's select dialog (Select) while one is up
        self.flow = None              # the speed dial's flow waiting on it (a generator: speeddial.py)
        self.after_dialog = None      # (when, row): the dialog's answer, once it has faded out
        self.off_dialog = False       # the dialog is up with the television off (Paragon TV's error, the home screen's)
        self.home = Home()            # skin.paragon's home screen, up while the television is off
        self.home_was_open = False
        self.notes_from_thread = collections.deque()   # toasts from background work, shown by redraw
        self.episodes = None          # a show's seasons and episodes (EpisodeBrowser) while they're up
        self.favorites = None         # favorite shows: the list, the scan, the pop-up (Favorites)
        self.browser = None           # On Demand's file browser (FileBrowser) while it's up
        self.after_browser = None     # (when, file): what it closed with, once it has slid away
        self.playback = None          # the Playback panel, its settings pages and the playing file's settings
        self.after_popup = None       # when Kodi's slider pop-up has gone
        self.playing_file = None
        self.back_to_live_at = None   # when to tune back after Special Programming (1 s after its note)
        self.video_info = VideoInfo(os.path.join(MEDIA, "ptv_flags"))
        self.muted = False
        self.volume_bar_until = 0.0   # Kodi's volume bar is up until then
        self._volume_stepped = 0.0    # when a volume key last stepped (time.monotonic: held keys' pace)
        self.progress = None          # Kodi's progress dialog (Progress), while a script has one up
        self.settings_window = None   # Kodi's add-on settings dialog (AddonSettings), while it's up
        self.settings_done = None     # what to do with its answer (the saved values, or None)
        self.addons_window = None     # skin.paragon's Paragon Add-ons window (ParagonAddons), while it's up
        self.artwork = None           # Paragon Paradex's artwork run while it goes: {"done", "total", "title", ...}
        self.progress_bar = Background(clock)   # Kodi's background progress bars
        self.blackout = False
        self.note = None
        self.note_until = 0.0
        self.notes = collections.deque()  # Kodi's toasts wait their turn (CGUIDialogKaiToast's queue)
        self.maintaining = None           # the maintenance thread while the day plan's maintenance runs
        self.maintenance_done = False
        self.view = QQuickView()
        self.view.setColor(QColor("black"))
        self.view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        font, family = load_font(data_dir)  # the box's Bebas Neue if it was copied in and reads, else ours
        self.view.rootContext().setContextProperty("kodiFont", metrics(font))
        self.view.setSource(QUrl.fromLocalFile(os.path.join(HERE, "qml", "Main.qml")))
        root = self.view.rootObject()
        root.setProperty("media", QUrl.fromLocalFile(MEDIA).toString())
        root.setProperty("fontFamily", family)
        if video:
            from .video import attach_video
            root.setProperty("video", True)            # see-through: the picture is under the scene
            self.video = attach_video(self.view, self.player)
        self.paragon_home = None
        self.transit = None               # Paragon Transit (ui/transit.py TransitLink) on a box that has it
        self.remote_notes = collections.deque()   # Kodi's GUI.ShowNotification from another box (sentry.api)
        self.sentry = None                # Paragon Sentry's viewer, while it's up (sentry.viewer)
        self.sentry_closed_at = None      # when it last closed (None: not yet opened since the start)
        self.sentry_on = self.sentry_settings().get("pr7tv_enabled") == "true"
        # Sentry's "Boot into Paragon Sentry": the box shows Sentry only (no Paragon TV, no day plan)
        self.sentry_only = self.sentry_settings().get("pr7tv_boot") == "true"
        if paragon_home:
            from .paragon_home import Link
            self.paragon_home = Link(self)
        self.home_storage = "/storage"    # where Paragon Home's folder is (its on / off switch)
        self.remote = Remote(self)
        self.view.installEventFilter(self.remote)
        self.timers = []
        jobs = [(200, self.redraw), (2000, self.tv_tick)] + ([(10000, self.schedule_tick)] if schedule else [])
        if schedule:
            QTimer.singleShot(int(PRESET_NOTICE_AFTER * 1000), self.announce_presets)
        for ms, fn in jobs:
            timer = QTimer()
            timer.timeout.connect(fn)
            timer.start(ms)
            self.timers.append(timer)
        if windowed:
            self.view.resize(1280, 720)
            self.view.show()
        else:
            # with no window manager (the standalone box) "full screen" is only a wish: the size is set too
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                self.view.setGeometry(screen.geometry())
            self.view.showFullScreen()

    def fit_window(self):
        """The window on the whole of the main screen, as it is now (a TV that came after the start, or a mode
        changed: with no window manager, nothing else does it)."""
        screen = QGuiApplication.primaryScreen()
        if screen is None or self.view.geometry() == screen.geometry():
            return
        if self.view.screen() is not screen:
            self.view.setScreen(screen)
        self.view.setGeometry(screen.geometry())
        self.view.showFullScreen()

    # -- the station ------------------------------------------------------------------------

    def home_select(self):
        """The home screen's Select: Paragon TV starts the television, Settings / LibreELEC open the box's settings,
        the Kodi add-ons on the menu say they aren't here yet."""
        chosen = self.home.selected
        if chosen == "paragontv":
            self.turn_on()
        elif chosen == "paradex":
            self.off_dialog = True
            self.start_flow(self._paradex())                       # Kodi's RunAddOn(script.paragon.paradex)
        elif chosen == "paragonaddons":
            # ActivateWindow(1115)
            self.addons_window = ParagonAddons(self._addons_on())
        elif chosen == "paragonhome":
            # Kodi's RunAddOn(script.paragon.home): its control panel (the box runs Paragon Home once it's set up)
            if self.paragon_home is None:
                self.notify("Paragon Home isn't set up on this box", heading="Paragon Home")
            else:
                self.paragon_home.open_panel()
        elif chosen == "transit":
            # Kodi's RunAddOn(script.paragon.transit): skin.paragon's home menu item (Transit)
            if self.transit is None:
                self.notify("Paragon Transit isn't set up on this box", heading="Paragon Transit")
            elif not self.transit.open_panel():
                self.notify("Paragon Transit is already open", heading="Paragon Transit")
        elif chosen == "settings":
            self.off_dialog = True
            self.start_flow(self._box_settings())
        elif chosen == "reboot":
            self.off_dialog = True
            self.start_flow(self._reboot())
        else:
            self.notify("%s isn't in PR7-TV yet" % self.home.name, heading="PR7-TV")

    # -- Paragon Paradex: artwork ----------------------------------------------------------------------------------

    PARADEX_CHOICES = [("Download missing artwork", ("tvshow", "movie")),
                       ("Download missing artwork: TV shows", ("tvshow",)),
                       ("Download missing artwork: movies", ("movie",))]

    def _paradex(self):
        row = yield ("select", "Paragon Paradex", [label for label, _kinds in self.PARADEX_CHOICES])
        if 0 <= row < len(self.PARADEX_CHOICES):
            self.start_artwork(self.PARADEX_CHOICES[row][1])

    def start_artwork(self, kinds=("tvshow", "movie"), quiet=False):
        """Paradex's artwork (engine/artwork.py) for the library's TV shows / movies, in a thread of its own: the
        pictures that are missing (posters and landscapes always, fanart unless pr7tv.json's "artwork" turns it
        off). quiet: no progress bar (after the master's maintenance, as Paradex's silent runs)."""
        from ..engine import artwork
        if self.artwork is not None:
            if not quiet:
                self.notify("Paradex is already downloading artwork", heading="Paragon Paradex")
            return False
        settings = self.station.artwork_settings()
        wanted = ("poster", "landscape") + (("fanart",) if settings.get("fanart", True) else ())
        targets = [t for t in artwork.targets(list(self.station.library.items), self._local_path) if t.kind in kinds]
        sources = artwork.Sources(fanarttv_key=settings.get("fanarttv_key"), tmdb_key=settings.get("tmdb_key"))
        job = {"done": 0, "total": len(targets), "title": "", "report": None, "quiet": quiet, "shown": False}

        def work():
            try:
                job["report"] = artwork.download(targets, sources, wanted,
                                                 progress=lambda done, total, title: job.update(done=done, title=title))
            except Exception as error:                     # noqa: BLE001 - told on the screen
                logging.getLogger("pr7tv").exception("artwork")
                job["report"] = {"error": str(error)}
        self.artwork = job
        threading.Thread(target=work, name="artwork", daemon=True).start()
        return True

    def _artwork_tick(self):
        """From redraw: the background bar while Paradex runs, its report once it's done."""
        job = self.artwork
        if job is None:
            return
        if job["report"] is None:
            if not job["quiet"]:
                percent = 100 * job["done"] // job["total"] if job["total"] else 0
                if not job["shown"]:
                    self.progress_bar.create("paradex", "Paragon Paradex", "Looking for artwork...")
                    job["shown"] = True
                self.progress_bar.update("paradex", percent, job["title"] or "Looking for artwork...")
            return
        self.artwork = None
        self.progress_bar.close("paradex")
        report = job["report"]
        if "error" in report:
            self.notify("Artwork failed: %s" % report["error"], heading="Paragon Paradex")
        elif not job["quiet"] or report["downloaded"]:
            self.notify("%d downloaded, %d already there, %d not found" % (
                report["downloaded"], report["local"], report["missing"]), heading="Paragon Paradex", seconds=6.0)

    # -- Kodi's add-on settings dialog (Addon.OpenSettings) -------------------------------------------------------

    PARAGON_TV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "addons", "script.paragontv")

    def open_addon_settings(self, addon, done=None):
        """Addon.OpenSettings(addon): Paragon TV's (its settings.xml in the data folder) or Paragon Home's (its
        addon_data settings.xml). done(saved values or None) when it closes."""
        if addon == "script.paragontv":
            definition = Definition(os.path.join(self.PARAGON_TV, "resources", "settings.xml"), read_strings(
                os.path.join(self.PARAGON_TV, "resources", "language", "resource.language.en_gb", "strings.po")))
            window = AddonSettings("Paragon TV", definition, dict(self.station.config.settings))
        elif addon == "script.paragonsentry":
            from ..paragonhome.kodi import read_settings
            definition = Definition(os.path.join(HERE, "addons", "script.paragonsentry", "resources", "settings.xml"))
            window = AddonSettings("Paragon Sentry", definition, read_settings(self.sentry_settings_file()))
        elif addon == "script.paragon.transit":
            from ..transit import ADDON as TRANSIT_ADDON
            from .transit import settings as transit_settings
            definition = Definition(os.path.join(TRANSIT_ADDON, "resources", "settings.xml"))
            window = AddonSettings("Paragon Transit", definition, transit_settings(self.transit_storage()))
        elif addon == "script.paragon.home" and self.paragon_home is None:
            self.notify("Paragon Home is off on this box (its switch in Paragon Add-ons)", heading="Paragon Home")
            return
        elif addon == "script.paragon.home":
            from ..paragonhome import ADDON
            from ..paragonhome.kodi import read_settings
            definition = Definition(os.path.join(ADDON, "resources", "settings.xml"))
            window = AddonSettings("Paragon Home", definition, read_settings(self._paragon_home_settings()))
        else:
            self.notify("Its settings aren't in PR7-TV yet", heading="PR7-TV")
            if done:
                done(None)
            return False
        window.addon = addon
        self.settings_window, self.settings_done = window, done
        return True

    # -- Paragon Sentry: another box's what's-playing, on this one (sentry.viewer, Sentry.qml) ----------------------

    SENTRY_REOPEN = 90.0      # its Kodi service looked every 30 s and started it again 60 s after finding it gone
    SENTRY_ONLY_REOPEN = 30.0  # a Sentry-only box: back a while after Back (the home screen: its settings)
    SENTRY_ONLY = ("This box shows Paragon Sentry only. To watch here, turn off \"Boot into Paragon Sentry\" in "
                   "Paragon Sentry's settings.")

    def set_sentry_only(self, only):
        """"Boot into Paragon Sentry" changed: on, the television goes off and stays off, the day plan stops, and
        Sentry comes up once the settings are closed (sentry_tick); off, the box is a Paragon TV box again."""
        if only and not self.sentry_only and self.station.on:
            self.station.turn_off()
        if only and not self.sentry_only:
            self.sentry_closed_at = None                 # up as soon as nothing else is
        self.sentry_only = only

    def sentry_settings(self):
        from ..paragonhome.kodi import read_settings
        return read_settings(self.sentry_settings_file())

    def set_sentry_on(self, on):
        """Paragon Add-ons' switch: on, Sentry opens now and at every start (and again a while after it's closed,
        with the television off), as its service ran it; off, it closes."""
        from ..paragonhome.kodi import write_settings
        values = self.sentry_settings()
        values["pr7tv_enabled"] = "true" if on else "false"
        write_settings(self.sentry_settings_file(), values)
        self.sentry_on = on
        if on:
            self.open_sentry()
        else:
            self.close_sentry()

    def open_sentry(self):
        """Its viewer, from its settings (the other box's address and port, a user name and password if it needs
        them): connecting first, as the add-on did; it opens once the other box answers."""
        from ..sentry.viewer import Sentry
        if self.sentry is not None:
            return
        settings = self.sentry_settings()
        ip = settings.get("remote_kodi_ip", "192.168.1.100").strip()
        if not ip:
            self.notify("Remote Kodi IP not configured. Please check settings.", heading="Paragon Sentry")
            self.sentry_closed_at = self.clock()
            return
        folder = os.path.join(os.path.dirname(self.sentry_settings_file()), "pr7tv")
        self.sentry = Sentry(ip, settings.get("remote_kodi_port", "8080"), settings.get("remote_kodi_username", ""),
                             settings.get("remote_kodi_password", ""), data_dir=folder)
        self.sentry.start()

    def close_sentry(self):
        if self.sentry is not None:
            self.sentry.stop()
            self.sentry = None
            self.sentry_closed_at = self.clock()
        self.show("sentry", {"open": False})

    def sentry_tick(self):
        """Each redraw: its notices and its connection box shown, its window drawn, and closed once it's done;
        switched on and not up, opened at the start and again SENTRY_REOPEN after it closed, while the television is
        off and nothing else is up."""
        sentry = self.sentry
        if sentry is None:
            idle = (not self.station.on and self.dialog is None and self.flow is None and self.settings_window is None
                    and self.addons_window is None and not self.shut_down)
            wait = self.SENTRY_ONLY_REOPEN if self.sentry_only else self.SENTRY_REOPEN
            if (self.sentry_on or self.sentry_only) and idle and (self.sentry_closed_at is None or
                                                                  self.clock() - self.sentry_closed_at >= wait):
                self.open_sentry()
            return
        for heading, message, seconds in sentry.notifications():
            self.notify(message, seconds=seconds, heading=heading)
        asked = sentry.dialog()
        if asked:
            self.off_dialog = not self.station.on
            self.start_flow(_ok_flow(*asked))
        view = sentry.view()
        if not view.get("open") and not sentry.running:
            self.sentry = None
            self.sentry_closed_at = self.clock()
            view = {"open": False}
        self.show("sentry", view)

    def sentry_key(self, key, text):
        """A key while Sentry is up: Up / Down its channels, the number keys (its own way), Back closes it."""
        if key == Qt.Key.Key_Up:
            name = "up"
        elif key == Qt.Key.Key_Down:
            name = "down"
        elif key in BACK_KEYS or key == Qt.Key.Key_Back:
            name = "back"
        elif text and text.isdigit():
            name = "digit" + text
        else:
            return True
        if self.sentry.key(name):
            self.close_sentry()
        return True

    def sentry_settings_file(self):
        """Paragon Sentry's settings, where Kodi kept them: addon_data/script.paragonsentry/settings.xml, beside
        Paragon TV's folder."""
        return os.path.join(os.path.dirname(os.path.realpath(self.station.data_dir)), "script.paragonsentry",
                            "settings.xml")

    def _paragon_home_settings(self):
        from ..paragonhome import HOME_ID
        return os.path.join(self.paragon_home.storage, ".kodi", "userdata", "addon_data", HOME_ID, "settings.xml")

    def _settings_closed(self):
        window, done = self.settings_window, self.settings_done
        self.settings_window = self.settings_done = None
        if window.saved is not None:
            if window.addon == "script.paragontv":
                from ..engine.config import write_settings_file
                config = self.station.config
                config.settings.update(window.saved)
                if config.folder:
                    write_settings_file(os.path.join(config.folder, "settings.xml"), config.settings, sort=True)
                    config.reload()
            elif window.addon == "script.paragon.transit":
                # where Kodi kept them, with what PR7-TV keeps there (the switch); its service reads them each round
                from ..paragonhome.kodi import read_settings, write_settings
                from .transit import settings_file
                path = settings_file(self.transit_storage())
                values = read_settings(path)
                values.update(window.saved)
                write_settings(path, values)
            elif window.addon == "script.paragonsentry":
                from ..paragonhome.kodi import read_settings, write_settings
                values = read_settings(self.sentry_settings_file())
                values.update(window.saved)
                write_settings(self.sentry_settings_file(), values)
                self.set_sentry_only(values.get("pr7tv_boot") == "true")
            else:
                from ..paragonhome.kodi import write_settings
                write_settings(self._paragon_home_settings(), window.saved)   # its service sees it change
        if done:
            done(window.saved)

    def settings_key(self, key):
        window = self.settings_window
        moves = {Qt.Key.Key_Up: window.up, Qt.Key.Key_Down: window.down, Qt.Key.Key_Left: window.left,
                 Qt.Key.Key_Right: window.right}
        if key in moves:
            moves[key]()
        elif key in BACK_KEYS:
            window.cancel()
            self._settings_closed()
        elif key in SELECT_KEYS:
            result = window.choose()
            if result is None:
                return True
            if result[0] == "ask":
                _ask, heading, value, hidden, setting = result
                self.off_dialog = True
                self.start_flow(self._ask_setting(heading, value, hidden, setting))
            elif result[0] == "action":
                self.settings_action(result[1])
                if result[2]:
                    self._settings_closed()
            elif result[0] == "closed":
                self._settings_closed()
        return True

    def _update_all_boxes(self):
        """Settings -> Update All Boxes Now: every satellite, then this box, into the newest PR7-TV (if newer)."""
        if not (yield ("yesno", "Update all boxes", "Check every box for a new PR7-TV and restart the ones that have "
                                                    "one? What's playing on them stops for a moment.")):
            return
        import threading
        from ..engine import satellites
        notes = self.notes_from_thread

        def work():
            try:
                satellites.update_all(self.station.config, notify=notes.append)
            except Exception as error:                     # noqa: BLE001 - told on the screen
                logging.getLogger("pr7tv").exception("update all boxes")
                notes.append("Updating the boxes failed: %s" % error)
        threading.Thread(target=work, name="update all boxes", daemon=True).start()
        self.notify("Updating all boxes...", heading="PR7-TV")

    def _ask_setting(self, heading, value, hidden, setting):
        answer = yield ("keyboard", heading, value, hidden)
        if self.settings_window is not None:
            self.settings_window.answer(setting, answer)

    def settings_action(self, action):
        """A settings action button (Kodi's builtin), where PR7-TV has the same thing; else a note."""
        import threading
        from ..engine import renamers
        station = self.station
        low = action.lower()

        def background(name, work, done_text):
            def run():
                try:
                    work()
                    if done_text:
                        self.notes_from_thread.append(done_text)
                except Exception as error:                  # noqa: BLE001 - told on the screen
                    logging.getLogger("pr7tv").exception("%s", name)
                    self.notes_from_thread.append("%s failed: %s" % (name, error))
            threading.Thread(target=run, name=name, daemon=True).start()
            self.notify("%s..." % name, heading="Paragon TV")

        for kind in ("video", "music"):
            if low in ("updatelibrary(%s)" % kind, "cleanlibrary(%s)" % kind):
                background("Updating the %s library" % kind, lambda k=kind: station.scan((k,)),
                           "The %s library is up to date" % kind)
                return
        for script, task, label in (("nfo_renamer_bumpers.py", "NFOBumpers", "Renaming bumpers"),
                                    ("nfo_renamer_movies.py", "NFOMovies", "Renaming movies"),
                                    ("nfo_renamer_television.py", "NFOTelevision", "Renaming TV shows")):
            if script in low:
                background(label, lambda t=task: renamers.run(t, station.config, station.local_path),
                           "%s: done" % label)
                return
        if low.startswith(("runscript(script.paragon.home", "runaddon(script.paragon.home")):
            # Paragon Home's own settings buttons (Open the control panel, Search for lights now, the scenes'
            # Choose..., Copy from the master now, Show the address and PIN): its default.py with those arguments,
            # as Kodi's RunScript ran it (the owner, 2026-01-02: "neither are in PR7-TV yet")
            arguments = [part.strip() for part in action.partition("(")[2].rstrip(")").split(",")[1:] if part.strip()]
            if self.paragon_home is None:
                self.notify("Paragon Home is off on this box (its switch in Paragon Add-ons)", heading="Paragon Home")
                return
            if not self.paragon_home.open_panel(tuple(arguments)):
                self.notify("Paragon Home is already open", heading="Paragon Home")
                return
            # a Choose... writes its setting itself while this window stays open: it's read back when the panel ends
            picked = re.search(r"(?:^|&)setting=([^&]+)", ",".join(arguments))
            self.paragon_home.picking = picked.group(1) if picked else None
            return
        if low.startswith(("runscript(script.paragon.transit", "runaddon(script.paragon.transit")):
            # Transit's own settings buttons: Open Paragon Transit, Add a box by its address..., Box status, Network
            arguments = [part.strip() for part in action.partition("(")[2].rstrip(")").split(",")[1:] if part.strip()]
            if self.transit is None:
                self.notify("Paragon Transit isn't set up on this box", heading="Paragon Transit")
            else:
                self.transit.open_panel(tuple(arguments))
            return
        if "ptv_push_to_satellites.py" in low:
            background("Pushing to the satellites",
                       lambda: station.push_to_satellites(notify=lambda m, heading="PTV Push":
                                                          self.notes_from_thread.append(m)), "Push: done")
            return
        if "ptv_satellite_alignment.py" in low:
            from ..engine import satellites
            background("Aligning the satellites",
                       lambda: satellites.align(station.config, notify=self.notes_from_thread.append), "")
            return
        if "pr7tv_update_all_boxes" in low:
            # with the television off, as the settings are: else the next redraw drops its question (0.0.61-0.0.77:
            # "nothing happened", the owner, 2026-12-11)
            self.off_dialog = not self.station.on
            self.start_flow(self._update_all_boxes())
            return
        if "ptv_test_master_connection.py" in low:
            from ..engine import satellites

            def test():
                preset = satellites.master_preset_reader(station.config, station.remote_paths.get("master"))(
                    "%sPreset" % time.strftime("%A"))
                self.notes_from_thread.append("The master answered (today's preset: %s)" % preset if preset is not None
                                              else "The master didn't answer, or this box isn't its satellite")
            background("Testing the master connection", test, "")
            return
        self.notify("That isn't in PR7-TV yet", heading="Paragon TV")

    def _addons_on(self):
        """Paragon Add-ons' switches that are on (besides Paragon TV's)."""
        return ({"script.paragonsentry"} if self.sentry_on else set()) | \
            ({"script.paragon.home"} if self.paragon_home is not None else set()) | \
            ({"script.paragon.transit"} if self.transit is not None and self.transit.service_on else set())

    def transit_storage(self):
        return self.transit.storage if self.transit is not None else self.home_storage

    def set_transit_on(self, on):
        """Paragon Add-ons' Paragon Transit switch: on, its service (the network watch and the offline alerts) runs
        on this box, now and at every start; off, it stops. Its speed dial opens from the home menu either way."""
        from .transit import switch
        if self.transit is None:
            self.notify("Paragon Transit isn't set up on this box", heading="Paragon Transit")
            return False
        switch(self.transit.storage, on)
        self.transit.set_service(on)
        self.notify("Paragon Transit is %s on this box" % ("on" if on else "off"), heading="Paragon Transit")
        return on

    def set_paragon_home_on(self, on):
        """Paragon Add-ons' Paragon Home switch: off, Paragon Home stops here now (its schedules, sequences, playback
        lighting and web remote) and stays off at every start; on, it runs again, if it's set up on this box."""
        from .paragon_home import Link, configured, switch
        if not on:
            switch(self.home_storage, False)
            if self.paragon_home is not None:
                self.paragon_home.stop()
                self.paragon_home = None
            self.notify("Paragon Home is off on this box", heading="Paragon Home")
            return False
        if not configured(self.home_storage):
            self.notify("Paragon Home isn't set up on this box", heading="Paragon Home")
            return False
        switch(self.home_storage, True)
        if self.paragon_home is None:
            self.paragon_home = Link(self, storage=self.home_storage)
        self.notify("Paragon Home is on on this box", heading="Paragon Home")
        return True

    def addons_key(self, key):
        window = self.addons_window
        if key == Qt.Key.Key_Up:
            window.up()
        elif key == Qt.Key.Key_Down:
            window.down()
        elif key in BACK_KEYS:
            self.addons_window = None
        elif key in SELECT_KEYS:
            what, addon = window.choose()
            if what == "configure":
                self.open_addon_settings(addon)
            elif addon == "script.paragontv":
                self.notify("Paragon TV is PR7-TV: it's always on", heading="Paragon Add-ons")
            elif addon == "script.paragonsentry":
                on = not self.sentry_on
                window.installed.discard(addon) if not on else window.installed.add(addon)
                self.set_sentry_on(on)
            elif addon == "script.paragon.home":
                on = self.set_paragon_home_on(self.paragon_home is None)
                window.installed.discard(addon) if not on else window.installed.add(addon)
            elif addon == "script.paragon.transit":
                on = self.set_transit_on(addon not in window.installed)
                window.installed.discard(addon) if not on else window.installed.add(addon)
            else:
                self.notify("That add-on isn't in PR7-TV yet", heading="Paragon Add-ons")
        return True

    def _standalone(self):
        from ..system import DATA
        return os.path.realpath(self.station.data_dir) == os.path.realpath(DATA)

    def _box_settings(self):
        """Settings / LibreELEC on the home screen: the box's own settings, in Kodi's select dialog."""
        import socket
        import subprocess
        from .. import __version__
        row = yield ("select", "Settings", ["Check for updates now", "Restart the box", "Shut down the box",
                                            "About this box"])
        if row == 3:
            try:
                addresses = subprocess.run(["hostname", "-I"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                           timeout=5).stdout.decode().split()
            except (OSError, subprocess.TimeoutExpired):
                addresses = []
            yield ("ok", "About this box", "Paragon PR7-TV %s\n%s  %s" % (
                __version__, socket.gethostname(), "  ".join(a for a in addresses if ":" not in a)))
            return
        if row not in (0, 1, 2):
            return
        if not self._standalone():
            yield ("ok", "Settings", "That's for a PR7-TV box: this is a try-out on a computer.")
            return
        if row == 0:
            def check():
                result = subprocess.run(["systemctl", "start", "pr7tv-update"], stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL)
                ready = os.path.lexists("/opt/pr7tv/next")
                self.notes_from_thread.append(("A new version is ready: it starts with the TV" if ready else
                                               "PR7-TV is up to date" if result.returncode == 0 else
                                               "Couldn't check for updates (no internet?)"))
            threading.Thread(target=check, name="update check", daemon=True).start()
            yield ("note", "Checking for updates...", "PR7-TV", 3.0)
            return
        verb, command = ("Restart", "reboot") if row == 1 else ("Shut down", "poweroff")
        if (yield ("yesno", "%s the box" % verb, "%s this box now?" % verb)):
            subprocess.Popen(["systemctl", command])

    def _reboot(self):
        """The home menu's Reboot (the owner, 2026-12-12): asked first, so a slip on the menu doesn't restart the box."""
        import subprocess
        if not self._standalone():
            yield ("ok", "Reboot", "That's for a PR7-TV box: this is a try-out on a computer.")
            return
        if (yield ("yesno", "Reboot", "Reboot this box now?")):
            subprocess.Popen(["systemctl", "reboot"])

    def sentry_playing(self):
        """What a Paragon Sentry on another box sees this box playing (sentry.api): None, or the recorded file with
        its title, kind (a song is "audio"), where it's at and how long it is, paused or not, the player's cache."""
        tv, player = self.station.tv, self.player
        if tv is None or tv.stopped or not player.path:
            return None
        item = None
        if tv.current and not tv.preempting:
            channel = tv.channels[tv.current - 1]
            item = channel.playlist.item(tv.playing_index)
            if item is not None and item.filename != player.path:
                item = None
        # the library's title for the file, as Kodi's Player.GetItem gave it (an episode's own, not its show's)
        library = self.station.library
        if getattr(self, "_titles_of", (None,))[0] is not library:
            self._titles_of = (library, {entry.file: entry for entry in library.items})
        entry = self._titles_of[1].get(player.path)
        title = (entry.title if entry else "") or os.path.splitext(os.path.basename(player.path))[0]
        duration = item.duration if item is not None else 0
        if not duration and hasattr(player, "duration"):
            duration = player.duration() or 0
        cache = player.cache_level() if hasattr(player, "cache_level") else 100
        playing = {"type": "audio" if is_audio(player.path) else "video", "file": player.path, "title": title,
                   "position": player.position() or 0, "duration": duration, "paused": player.is_paused(),
                   "cache": cache}
        if entry is not None:
            # what Kodi's Player.GetItem said of a library item (Paragon Transit's Box status: "Show S01E02 Title")
            from ..engine.library import EPISODES, MOVIES, SONGS
            playing.update(kind={EPISODES: "episode", MOVIES: "movie", SONGS: "song"}.get(entry.kind, "unknown"),
                           showtitle=entry.showtitle, season=entry.season, episode=entry.episode,
                           artist=entry.artist)
        return playing

    def plan_has_it_on(self):
        """Starting up: on, unless the day plan has the television off right now (a box started mid-way through
        the working day stays off until the plan's next startup; scheduler.television_should_be_on)."""
        if self.sentry_only:
            logging.getLogger("pr7tv").info("Paragon Sentry only: the television stays off")
            return False
        if not self.schedule:
            return True
        wanted = self.station.scheduler.television_should_be_on(_now(self.clock()))
        if wanted is False:
            logging.getLogger("pr7tv").info("the day plan has the television off now: starting off")
            return False
        return True

    def turn_on(self):
        if self.sentry_only:
            self.notify(self.SENTRY_ONLY, seconds=6.0, heading="Paragon Sentry")
            return False
        if not self.station.turn_on():
            if self.dialog is None and self.flow is None:
                # Overlay.validateChannels -> Error(): Kodi's OK dialog, "Error" (Kodi's string 257) and Paragon
                # TV's 30038; instead of a black screen. Paragon TV then ended; PR7-TV stays off (Enter tries again).
                self.off_dialog = True
                self.start_flow(_error_flow(NO_CHANNELS))
            return False
        tv = self.station.tv
        if isinstance(self.player, StandInPlayer):
            self.player.length_of = self._length_of
        logos = os.path.join(self.station.data_dir, "logos")
        self.state = ScreenState(tv, self.station.config, logos, os.path.join(MEDIA, "icon.png"),
                                 local_path=self._local_path, artist_of=self._artist_of,
                                 bugs_dir=os.path.join(self.station.data_dir, "cache", "ChannelBug"))
        self.state.channel_changed(self.clock())
        if self.channel99 is not None:
            self.channel99.end()
        self.channel99 = self.channel99_pages(tv)
        # Paragon TV's guide logo when a channel has none: resources/images/Default.png, which it
        # doesn't ship (so nothing is drawn); kept as a name that doesn't exist.
        self.guide = Guide(tv, self.station.config, logos, clock=self.clock, local_path=self._local_path,
                           default_logo=os.path.join(MEDIA, "Default.png"))
        self.sidebar = Sidebar()
        self.speed_dial = SpeedDial(tv, self.station.config, self.station.data_dir, logos,
                                    show_art=lambda name, path: find_show_art(
                                        name, path, self.station.library.items, self._local_path),
                                    library_items=lambda: self.station.library.items)
        self.playback = Playback(Store(self.station.data_dir))
        self.playing_file = None
        self.favorites = Favorites(tv, self.station.config, self.station.data_dir, logos,
                                   os.path.join(MEDIA, "icon.png"), library_items=lambda: self.station.library.items,
                                   local_path=self._local_path, clock=self.clock)
        # the number keys' speed dial: the overlay's (speeddial.json, else the settings)
        tv.speed_dial = load_overlay(self.station.data_dir, self.station.config)[0]
        tv.on_demand_ended = self.return_from_on_demand
        self.back_to_live_at = None
        self.after_sidebar = self.dialog = self.flow = self.after_dialog = self.episodes = None
        if self.settings_window is not None:
            self.settings_window.cancel()
            self._settings_closed()
        self.addons_window = None
        self._scan_if_empty()
        return True

    def channel99_pages(self, tv):
        """Channel 99's pages for this television (pr7tv/channel99)."""
        from ..channel99 import boxstats, calendar, knowledge, library, recent, server, spotlight, weather
        from ..engine import satellites
        station, config = self.station, self.station.config
        items = lambda: station.library.items              # noqa: E731
        master_settings = station.remote_paths.get("master", {}).get("settings", satellites.LIBREELEC_SETTINGS)

        def place():
            return config.get("WeatherZip") or weather.master_setting(config, "WeatherZip", master_settings)

        def master_ip():
            return config.get("SatelliteMasterIP") if config.get("SatelliteMode") == "true" else ""

        pages = {
            "calendar": calendar.Calendar(config.get, items, self._local_path),
            "recentlyadded": recent.RecentlyAdded(station.data_dir, items, self._local_path),
            "recommendations": spotlight.Spotlight(lambda: tv.channels, station.data_dir, config.get, self._local_path,
                                                   os.path.join(station.data_dir, "logos"),
                                                   os.path.join(MEDIA, "icon.png"), clock=self.clock),
            "serverstats": server.ServerStats(),
            "mysqlstats": library.LibraryStats(items, config.get, self.started_at, clock=self.clock),
            "kodiboxstats": boxstats.BoxStats(master_ip),
            "knowledge": knowledge.Knowledge(),
        }
        forecast = weather.Weather(station.data_dir, place, os.path.join(MEDIA, "weather"),
                                   sunset_icons=lambda: config.get("SunsetIcons") == "true",
                                   sunset_minutes=lambda: config.get("SunsetWindowMinutes"))
        return channel99_hub.Hub(pages, forecast, station.data_dir, clock=self.clock,
                                 notify=lambda message, seconds=3.0: self.notify(message, seconds))

    def channel99_view(self, tv):
        """Channel 99's properties for the overlay, while it has anything up (else None)."""
        hub = self.channel99
        if hub is None:
            return None
        if tv is None or tv.stopped:
            return None
        hub.follow(tv.current, tv.tunes)
        hub.tick()
        if not hub.active and hub.showing() is None:
            return None
        import datetime
        now = datetime.datetime.fromtimestamp(self.clock())
        return {"props": hub.view(), "time": now.strftime("%I:%M %p").lstrip("0"),
                "date": "%s, %s %d, %d" % (now.strftime("%A"), now.strftime("%B"), now.day, now.year)}

    def _scan_if_empty(self):
        """With no library saved yet (a new data folder, a try-out), read it from the shares in the
        background: Kodi always had its library; the speed dial's shows and the episode lists need it."""
        import threading
        station = self.station
        if station.library.items or getattr(self, "_scanning", False) or not any(station.sources.values()):
            return
        self._scanning = True

        def scan():
            log = logging.getLogger("pr7tv")
            log.info("library: none saved yet - reading it from the shares in the background (TV and films first)")
            try:
                station.scan(("video",))           # the shows first: songs' tags take longest
                station.scan(("music",))
            except Exception:                      # noqa: BLE001 - a failed read leaves what it had
                log.exception("library: reading it failed")
        threading.Thread(target=scan, name="library-scan", daemon=True).start()

    def _length_of(self, path):
        tv = self.station.tv
        if tv and tv.on_demand == path:                     # Special Programming: the episode's length
            for item in self.station.library.items:
                if item.file == path:
                    return item.duration or item.runtime
            return 0
        item = tv.channels[tv.current - 1].playlist.item(tv.playing_index) if tv and tv.current else None
        return item.duration if item and item.filename == path else 0

    def _local_path(self, recorded):
        for mounts in self.station.sources.values():
            for mount in mounts:
                prefix = mount.recorded.rstrip("/") + "/"
                if recorded.startswith(prefix):
                    return os.path.join(mount.local, *recorded[len(prefix):].split("/"))
        return None

    def _artist_of(self, recorded):
        for item in self.station.library.items:
            if item.file == recorded:
                return item.artist
        return ""

    def time_left(self):
        """Seconds left of what's playing (Kodi's TimeRemaining), or None when nothing plays."""
        tv = self.station.tv
        if tv is None or tv.stopped or not tv.current or not self.player.is_playing():
            return None
        item = tv.channels[tv.current - 1].playlist.item(tv.playing_index)
        position = self.player.position()
        return item.duration - position if item and position is not None else None

    def tv_tick(self):
        self.player.check_end()
        self.station.reload_library()        # a satellite: the master's library list, when it has pushed one
        tv = self.station.tv
        if tv and not tv.stopped and not tv.tick():
            self.station.turn_off()
        if (self.restart_when and not self.station.on and self.maintaining is None and not self.station.busy.locked()
                and os.path.exists(self.restart_when)):
            logging.getLogger("pr7tv").info("the television is off and a new version is ready: restarting into it")
            self.quit(RESTART_CODE)

    def redraw(self):
        self.player.check_end()
        if self.paragon_home is not None:
            self.paragon_home.tick()
        if self.transit is not None:
            self.transit.tick()
        while self.remote_notes:
            heading, message, seconds, image = self.remote_notes.popleft()
            self.notify(message, seconds=seconds, heading=heading, image=image)
        if getattr(self, "sentry_api", None) is not None:
            self.sentry_api.set_playing(self.sentry_playing())
        self.sentry_tick()
        if self.after_sidebar and self.clock() >= self.after_sidebar[0]:
            action, self.after_sidebar = self.after_sidebar[1], None
            self.sidebar_action(action)
        if self.back_to_live_at is not None and self.clock() >= self.back_to_live_at:
            self.back_to_live_at = None
            tv = self.station.tv
            if tv and not tv.stopped and tv.return_to_live():
                self.state.channel_changed(self.clock())
        if self.playback and self.player.path != self.playing_file:
            self.playing_file = self.player.path
            if self.playing_file:
                self.playback.file_started(self.playing_file)
                self.apply_playback()
        if self.after_popup is not None and self.clock() >= self.after_popup:
            self.after_popup = None
            if self.playback:
                self.playback.popup = None
        if self.after_browser and self.clock() >= self.after_browser[0]:
            chosen, self.after_browser, self.browser = self.after_browser[1], None, None
            self.on_demand_chosen(chosen)
        if self.after_dialog and self.clock() >= self.after_dialog[0]:
            row, self.after_dialog = self.after_dialog[1], None
            self.dialog = None
            self.resume_flow(row)
        tv = self.station.tv
        if self.state is None or tv is None or tv is not self.state.tv:
            if tv is not None and not tv.stopped and self.sentry_only:
                self.station.turn_off()
            elif tv is not None and not tv.stopped:
                self.state = None
                self.turn_on()
            view = {"on": False}
        else:
            view = self.state.view(self.clock())
            channel99 = self.channel99_view(tv)
            if channel99 is not None:
                view["channel99"] = channel99
        if (tv is None or tv.stopped) and self.channel99 is not None and self.channel99.active:
            self.channel99.end()              # the television went off (Overlay.end)
        root = self.view.rootObject()
        self.show("view", view)
        guide = self.guide
        if guide and guide.open and (tv is None or tv.stopped or guide.tv is not tv):
            self.close_guide()
        off = tv is None or tv.stopped
        if off:
            if self.sidebar:
                self.sidebar.close()
            if self.speed_dial:
                self.speed_dial.close()
            self.video_info.close()
            self.after_sidebar = self.episodes = None
            if not self.off_dialog:            # (Paragon TV's error stays up with the television off)
                self.dialog = self.flow = self.after_dialog = None
            self.browser = self.after_browser = None
            if self.playback:
                self.playback.close()
        self.show("guide", guide.view() if guide and guide.open else {"open": False})
        home_open = tv is None or tv.stopped
        if home_open and not self.home_was_open:
            self.home.reset()                  # Paragon TV selected each time the television goes off
        self.home_was_open = home_open
        self.show("home", self.home.view(home_open, self.clock()))
        while self.notes_from_thread:
            self.notify(self.notes_from_thread.popleft(), heading="PR7-TV")
        sidebar = self.sidebar.view(self.clock(), self.time_left()) if self.sidebar else {"open": False}
        self.show("sidebar", sidebar)
        self.show("speedDial", self.speed_dial.view() if self.speed_dial and self.speed_dial.open
                         else {"open": False})
        select = self.dialog.view() if isinstance(self.dialog, Select) else {"open": False}
        confirm = self.dialog.view() if isinstance(self.dialog, Confirm) else {"open": False}
        if not isinstance(self.dialog, Confirm) and self.progress is not None:
            confirm = self.progress.view()
        if self.transit is not None and self.transit.on_screen:
            # skin.paragon: while Transit is on screen (Window(Home).Property(ParagonTransit.Running)) its menus,
            # questions and progress are drawn over TRANSIT SLOT BG.png (BackgroundItems33 / 11)
            select, confirm = dict(select, transit=True), dict(confirm, transit=True)
        rows = select.pop("labels", None) if select.get("open") else None
        self.show("selectRows", rows if rows is not None else self._shown.get("selectRows", []))
        self.show("select", select)
        self.show("confirm", confirm)
        self.show("progressBar", self.progress_bar.view())
        covered = self.dialog is not None
        self.show("addonSettings", dict(self.settings_window.view(), covered=covered)
                         if self.settings_window is not None else {"open": False})
        self.show("paragonAddons", dict(self.addons_window.view(),
                                               covered=covered or self.settings_window is not None)
                         if self.addons_window is not None else {"open": False})
        self.show("addonWindow", dict(self.transit.window_view(), covered=covered)
                  if self.transit is not None else {"open": False})
        self.show("keyboard", self.dialog.view() if isinstance(self.dialog, Keyboard) else {"open": False})
        browser = dict(self.browser.view(), genre=self.genre_picture()) if self.browser else {"open": False}
        rows = browser.pop("labels", None)
        self.show("browserRows", rows if rows is not None else self._shown.get("browserRows", []))
        self.show("browser", browser)
        self.show("playback", self.playback_view() if self.playback and self.playback.open and not off
                         else {"open": False})
        self.show("episodes", self.episodes.view() if self.episodes and self.episodes.open else {"open": False})
        if self.favorites and not off:
            self.favorites.tick()
        self.show("favorite", self.favorites.popup if self.favorites and not off else None)
        self.show("videoInfo", self.video_info.view(self.player.media_info() if self.video_info.open else {}))
        self.show("blackout", self.blackout)
        self._artwork_tick()
        if self.maintenance_done:
            self.maintenance_done, self.maintaining = False, None
            if self.station.config.get("SatelliteMode") != "true":
                self.start_artwork(quiet=True)       # the master: every new show and movie gets its pictures
            # what was due while maintenance ran (Paragon TV started a First Startup it had overrun)
            for late in self.station.scheduler.maintenance_done(_now(self.clock())):
                self.do_step(late)
        if self.note and self.clock() >= self.note_until:
            self.note = None
        if self.note is None and self.notes:
            self.note, seconds = self.notes.popleft()
            self.note_until = self.clock() + seconds
        self.show("note", self.note)
        self.show("volumeBar", self.volume_bar_view())

    # -- the guide ---------------------------------------------------------------------------

    def open_guide(self):
        """Paragon TV's showEPG: the info goes, "coming up" waits, the guide opens on what's on now."""
        now = self.clock()
        self.state.hide_info()
        self.state.next_check = float("inf")
        if not self.guide.show(now):
            self.close_guide()

    def close_guide(self):
        if self.guide:
            self.guide.close()
        if self.state:
            self.state.next_check = self.clock() + COMING_UP_CHECK

    def guide_key(self, key):
        """A key while the guide is up: it takes them all."""
        guide, now = self.guide, self.clock()
        if key == Qt.Key.Key_Up:
            guide.up()
        elif key == Qt.Key.Key_Down:
            guide.down()
        elif key == Qt.Key.Key_Left:
            guide.left()
        elif key == Qt.Key.Key_Right:
            guide.right()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            closed, result = guide.press_select()
            if closed:
                self.close_guide()
                if result and result[0] == "tune":
                    tv = self.station.tv
                    if tv.set_channel(result[1]):
                        self.state.channel_changed(now)
                elif result and result[0] == "later":
                    self.notes.append((tune_in_note(result), NOTE_SECONDS))
                    self.redraw()
        elif key in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace, Qt.Key.Key_G, Qt.Key.Key_X):
            self.close_guide()
        return True

    # -- the sidebar and the speed dial -----------------------------------------------------------

    # -- the day plan -----------------------------------------------------------------------------

    def announce_presets(self):
        """Paragon TV's preset timer, as it started with Kodi: "10-Phase preset system started", then 3 s later
        "Today's preset: Alpha" (PTV Preset Timer, 3 s each), when the preset system or Satellite Mode is on. So the
        owner sees at a launch that the day plan is running (2026-12-10). Today's preset is worked out on a thread: a
        satellite asks the master over SSH."""
        scheduler = self.station.scheduler
        if not scheduler.enabled():
            return
        self.notify("10-Phase preset system started", 3.0, heading="PTV Preset Timer")
        notes, now = self.notes, _now(self.clock())

        def today():
            try:
                name = scheduler.preset_for(now)
            except Exception:                        # noqa: BLE001 - no notice, as Paragon TV with no preset
                logging.getLogger("pr7tv").exception("today's preset")
                return
            if name:
                time.sleep(3.0)
                notes.append((self._toast("Today's preset: %s" % name, "PTV Preset Timer"), 3.0))
        threading.Thread(target=today, name="today's preset", daemon=True).start()

    def schedule_tick(self):
        """Every 10 s: the day plan's due steps (Station.tick's work), maintenance in a thread of its own
        so the screen stays alive while the shares are read; the later steps wait for it, as the scheduler
        holds them until maintenance_done."""
        if self.maintaining is not None or self.sentry_only:
            return                                     # a Sentry-only box: no day plan at all
        for step in self.station.scheduler.due(_now(self.clock())):
            if step.kind == "maintenance":
                self._announce(step)
                notes = self.notes

                def work(tasks=step.tasks):
                    try:
                        self.station.maintenance(tasks, notify=lambda m, heading="PTV Scheduler", seconds=5.0:
                                                 notes.append((self._toast(m, heading), seconds)))
                    except Exception:                    # noqa: BLE001 - a failed run still ends maintenance
                        logging.getLogger("pr7tv").exception("maintenance failed")
                    self.maintenance_done = True
                self.maintaining = threading.Thread(target=work, name="maintenance", daemon=True)
                self.maintaining.start()
                return
            self.do_step(step)

    def do_step(self, step):
        self._announce(step)
        if step.kind == "push":
            if step.push:                        # Paragon TV's RunScript: the push goes on by itself
                notes = self.notes
                threading.Thread(target=self.station.push_to_satellites, name="push", daemon=True, kwargs={
                    "notify": lambda m, heading="PTV Push": notes.append((self._toast(m, heading), 5.0))}).start()
            return
        self.station.do(step)
        if step.kind == "startup" and step.phase == 9:
            self.notes.append((self._toast("Final startup complete: %s" % step.preset, "PTV Preset Timer"), 5.0))

    def _announce(self, step):
        message = step_note(step)
        if message:
            self.notes.append((self._toast(message, "PTV Preset Timer"), 5.0))

    @staticmethod
    def _toast(message, heading="PTV Scheduler"):
        return {"heading": heading, "message": message, "image": os.path.join(MEDIA, "icon.png")}

    def notify(self, message, seconds=SHORT_NOTE_SECONDS, heading="Paragon TV", image=None):
        """Kodi's Notification(heading, message, time, icon): Paragon TV's icon unless another is given (Paragon
        Transit's notices show its own)."""
        self.notes.append(({"heading": heading, "message": message, "image": image or os.path.join(MEDIA, "icon.png")},
                           seconds))
        if self.note is not None and self.clock() >= self.note_until:
            self.note = None                     # its time is up (the screen just hasn't been redrawn)
        if self.note is None:
            self.note, seconds = self.notes.popleft()
            self.note_until = self.clock() + seconds

    def not_yet(self, what):
        self.notify("%s isn't in PR7-TV yet" % NOT_YET.get(what, what), heading="PR7-TV")

    def open_sidebar(self):
        self.sidebar.show()

    def sidebar_key(self, key):
        """A key while the sidebar is up (or sliding out: those are swallowed)."""
        sidebar = self.sidebar
        if not sidebar.open:
            return True
        if key == Qt.Key.Key_Up:
            sidebar.up()
        elif key == Qt.Key.Key_Down:
            sidebar.down()
        elif key in SELECT_KEYS:
            self.after_sidebar = (self.clock() + SLIDE_SECONDS, sidebar.select())
        elif key in BACK_KEYS or key == Qt.Key.Key_Right:
            sidebar.close()
        return True

    def sidebar_action(self, action):
        """Overlay.showSidebar, once the sidebar has closed with an action."""
        tv = self.station.tv
        if tv is None or tv.stopped:
            return
        if action == "epg":
            self.open_guide()
        elif action == "speeddial":
            self.speed_dial.show()
            self.station.tv.speed_dial = self.speed_dial.channels   # the overlay shares the window's from now on
        elif action == "mute":
            self.set_muted(not self.muted)
            self.notify("Muted" if self.muted else "Unmuted")
        elif action == "browse":
            # Kodi's Dialog().browse(1, "Browse Videos", "video", ".avi|.flv|.mkv|.mp4|.strm|.ts")
            sources = [(m.recorded.rstrip("/").split("/")[-1], m.local, m.recorded) for m in self.station.sources["video"]]
            self.browser = FileBrowser(sources)
        elif action == "settings":
            self.playback.show()             # Paragon TV: ActivateWindow(videoosd)
        elif action == "favorites":
            self.start_flow(self.favorites.menu())
        elif action == "codecinfo":
            self.video_info.show(self.player.media_info(), self.now_playing_art())
        elif action == "blackout":
            self.blackout = not self.blackout
            self.notify("Blackout Activated" if self.blackout else "Blackout Deactivated")
        elif action == "homespeeddial":
            # RunScript(script.paragon.home,action=speeddial): Paragon Home's speed dial as a fire launcher, its
            # pick list drawn over the channel, which plays on (the owner, 2026-12-12)
            if self.paragon_home is None:
                self.notify("Paragon Home isn't set up on this box", heading="Paragon Home")
            elif not self.paragon_home.open_panel(("action=speeddial",)):
                self.notify("Paragon Home is busy", heading="Paragon Home")
        else:
            self.not_yet(action)

    def genre_picture(self):
        """The file browser's picture: skin.paragon's flags/genre/<television|movies>/<VideoPlayer.Genre>.png for
        what's playing, from DATA/skin (tools/try_pr7tv.sh copies the folder from a box: 58 MB, not in
        this repository), else "" (the window's own Paragon Landscape v4.png)."""
        tv = self.station.tv
        path = tv.on_demand
        if path is None and tv.current:
            item = tv.channels[tv.current - 1].playlist.item(tv.playing_index)
            path = item.filename if item else None
        for item in self.station.library.items if path else ():
            if item.file == path:
                kind = "television" if item.kind == "episodes" else "movies"
                found = os.path.join(self.station.data_dir, "skin", "flags", "genre", kind, " / ".join(item.genres) + ".png")
                return found if item.genres and os.path.exists(found) else ""
        return ""

    def browser_key(self, key):
        """A key while On Demand's file browser is up (or sliding away: swallowed)."""
        browser = self.browser
        if not browser.open:
            return True
        chosen = None
        if key == Qt.Key.Key_Up:
            browser.up()
        elif key == Qt.Key.Key_Down:
            browser.down()
        elif key == Qt.Key.Key_Left:
            browser.left()
        elif key == Qt.Key.Key_Right:
            browser.right()
        elif key in SELECT_KEYS:
            chosen = browser.choose()
        elif key == Qt.Key.Key_Backspace:
            browser.back()
        elif key == Qt.Key.Key_Escape:
            browser.cancel()
        if not browser.open:
            self.after_browser = (self.clock() + browser.close_seconds, chosen)
        return True

    def on_demand_chosen(self, recorded):
        """Overlay.showSidebar's "browse": a file picked (and there) plays as Special Programming."""
        tv = self.station.tv
        if not recorded or tv is None or tv.stopped:
            return
        local = self._local_path(recorded)
        if local and os.path.exists(local):
            self.special_programming(recorded)

    # -- Playback --------------------------------------------------------------------------------

    def apply_playback(self):
        if hasattr(self.player, "apply_settings"):
            self.player.apply_settings(self.playback.settings, self.playback.store.passthrough)

    def _audio_page(self):
        return self.playback.audio_page(self.player.audio_streams(), self.player.playing_passthrough())

    def refresh_page(self):
        """The page's values after a change, the focus and scroll kept."""
        page = self.playback.page
        if page is None:
            return
        fresh = self.playback.video_page() if page.kind == "video" else self._audio_page()
        page.rows = fresh.rows

    def playback_view(self):
        pb = self.playback
        view = {"open": True, "focus": pb.focus, "page": pb.page.view() if pb.page else {"open": False},
                "popup": pb.popup.view() if pb.popup else {"open": False}}
        return view

    def playback_key(self, key):
        """A key while Playback (the panel, a settings page or the slider pop-up) is up."""
        pb = self.playback
        if pb.popup is not None:
            popup = pb.popup
            if not popup.open:
                return True
            if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                popup.slide(-1 if key == Qt.Key.Key_Left else 1)
                pb.settings[popup.setting] = popup.value
                self.apply_playback()
                self.refresh_page()
            elif key in SELECT_KEYS or key in BACK_KEYS:
                popup.open = False
                self.after_popup = self.clock() + popup.close_seconds
            return True
        page = pb.page
        if page is not None:
            row = page.focused_row()
            if key == Qt.Key.Key_Up:
                page.up()
            elif key == Qt.Key.Key_Down:
                page.down()
            elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                if row and row["type"] == "slider":
                    pb.amplify(-1 if key == Qt.Key.Key_Left else 1)
                    self.apply_playback()
                    self.refresh_page()
                elif row:
                    page.to_close()
            elif key in SELECT_KEYS:
                if row is None:
                    pb.page = None                  # Close
                elif row["type"] == "popup":
                    pb.popup = pb.popup_for(row["id"])
                elif row["id"] == "audio_stream":
                    self.start_flow(self._choose_stream())
                elif row["id"] == "passthrough":
                    pb.store.passthrough = not pb.store.passthrough
                    pb.store.save()
                    self.apply_playback()
                    self.refresh_page()
                elif row["id"] == "subtitles":
                    pb.settings["subtitles"] = not pb.settings["subtitles"]
                    self.apply_playback()
                    self.refresh_page()
                elif row["id"] == "default":
                    self.start_flow(self._make_default())
            elif key in BACK_KEYS:
                pb.page = None
            return True
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            pb.focus = "audio" if key == Qt.Key.Key_Down else "video"
        elif key in SELECT_KEYS:
            pb.page = pb.video_page() if pb.focus == "video" else self._audio_page()
        elif key in BACK_KEYS:
            pb.close()
        return True

    def _choose_stream(self):
        """Audio stream: Kodi's list setting, a select dialog of the file's streams."""
        streams = self.player.audio_streams()
        if not streams:
            labels, current = ["None"], 0
        else:
            labels = [stream_label(lang, name, i, len(streams)) for i, (lang, name) in enumerate(streams)]
            current = max(self.playback.settings["audio_stream"], 0)
        choice = yield ("select", "Audio stream", labels, [current])
        if streams and choice >= 0:
            self.playback.settings["audio_stream"] = choice
            self.apply_playback()
            self.refresh_page()

    def _make_default(self):
        if (yield ("yesno", "Set as default for all media", "This will reset any previously saved values. Are you sure?")):
            self.playback.store.make_default(self.playback.settings)

    def now_playing_art(self):
        """PTV.NowPlaying.Landscape: the playing show's folder art (Special Programming's episode, or the
        channel's item)."""
        tv = self.station.tv
        path = tv.on_demand
        if path is None:
            item = tv.channels[tv.current - 1].playlist.item(tv.playing_index) if tv.current else None
            path = item.filename if item else ""
        return self.state.show_art(path) if path else ""

    def video_info_key(self, key):
        """Video Info: an arrow, Select or Back closes it; other keys do nothing."""
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right) + SELECT_KEYS + BACK_KEYS:
            self.video_info.close()
        return True

    def speed_dial_key(self, key):
        """A key while the speed dial is up."""
        dial, now = self.speed_dial, self.clock()
        moves = {Qt.Key.Key_Up: "up", Qt.Key.Key_Down: "down", Qt.Key.Key_Left: "left", Qt.Key.Key_Right: "right"}
        if key in moves:
            dial.move(moves[key])
        elif key in SELECT_KEYS:
            self.start_flow(dial.press())
        elif key in BACK_KEYS:
            dial.close()
        elif key in (Qt.Key.Key_C, Qt.Key.Key_Menu):
            self.start_flow(dial.context())     # the context menu (a long press): the slot's menu
        return True

    def start_flow(self, flow):
        self.flow = flow
        self.resume_flow(None, first=True)

    def resume_flow(self, answer, first=False):
        """Run the speed dial's flow to its next dialog, or to its end and then what it ends with."""
        while self.flow is not None:
            try:
                request = next(self.flow) if first else self.flow.send(answer)
            except StopIteration as end:
                self.flow = None
                if self.off_dialog:
                    self.off_dialog = False
                    return
                self.speed_dial_done(end.value)
                return
            first = False
            if request[0] == "select":
                self.dialog = Select(request[1], request[2], preselect=request[3] if len(request) > 3 else ())
                return
            kind = request[0]
            if kind == "multiselect":
                self.dialog = Select(request[1], request[2], multi=True, preselect=request[3])
                return
            if kind in ("yesno", "ok"):
                self.dialog = Confirm(request[1], request[2], yes_no=kind == "yesno",
                                      yes_label=request[3] if len(request) > 3 else "",
                                      no_label=request[4] if len(request) > 4 else "")
                return
            if kind == "keyboard":              # ("keyboard", heading, text[, hidden]): the text, or None
                self.dialog = Keyboard(request[1], request[2], hidden=len(request) > 3 and request[3])
                return
            if kind == "tune":                  # a channel change, then the flow carries on
                tv = self.station.tv
                answer = tv.set_channel(request[1])
                if answer:
                    self.state.channel_changed(self.clock())
            elif kind == "note":                # ("note", message, heading[, seconds]): Kodi's notification
                self.notify(request[1], heading=request[2], seconds=request[3] if len(request) > 3 else 2.0)
                answer = None
            else:
                raise ValueError("unknown dialog request %r" % (request,))

    def speed_dial_done(self, action):
        """Overlay.showSpeedDialMenu, once the window has closed with an action."""
        if not action:
            return
        tv, now = self.station.tv, self.clock()
        if action[0] == "channel":
            if tv.set_channel(action[1]):
                self.state.channel_changed(now)
        elif action[0] == "playshow":
            # Overlay.openShowLibrary: the show's seasons, then its episodes
            self.episodes = EpisodeBrowser(action[1], self.station.library.items, self._local_path)

    def special_programming(self, path):
        """Overlay.preemptChannelWithShow: the episode plays in place of the channel."""
        logging.getLogger("pr7tv").info("special programming: %s", path)
        self.station.tv.preempt(path)
        self.state.hide_info()
        self.notify("Special Programming", seconds=3.0)

    def return_from_on_demand(self):
        """Overlay.returnFromOnDemand, as the owner has it (OnDemandReturnMode "Always return to live"; the
        other three ways back and "ask each time" aren't wanted): the note, then a second later the channel
        where it is live now."""
        tv = self.station.tv
        if not tv or not tv.preempting or self.back_to_live_at is not None:
            return
        self.notify("Returning to live programming...already in progress", seconds=4.0)
        self.back_to_live_at = self.clock() + 1.0

    def episodes_key(self, key):
        """A key while a show's seasons / episodes are up."""
        browser = self.episodes
        if key == Qt.Key.Key_Up:
            browser.up()
        elif key == Qt.Key.Key_Down:
            browser.down()
        elif key in SELECT_KEYS:
            chosen = browser.select()
            if chosen:
                self.episodes = None
                self.special_programming(chosen)
        elif key in BACK_KEYS:
            browser.back()
            if not browser.open:
                self.episodes = None
        return True

    def select_key(self, key):
        """A key while Kodi's select dialog is up (or fading out: swallowed)."""
        dialog = self.dialog
        if not dialog.open:
            return True
        if key == Qt.Key.Key_Up:
            dialog.up()
        elif key == Qt.Key.Key_Down:
            dialog.down()
        elif key == Qt.Key.Key_Left:
            dialog.left()
        elif key == Qt.Key.Key_Right:
            dialog.right()
        elif key in SELECT_KEYS:
            answer = dialog.choose()
            if not dialog.open:                 # (a multiselect row is ticked with the dialog still up)
                self.after_dialog = (self.clock() + dialog.close_seconds, answer)
        elif key in BACK_KEYS:
            self.after_dialog = (self.clock() + dialog.close_seconds, dialog.cancel())
        return True

    def quit(self, code=0):
        self.shutdown()            # while the window is still up
        QGuiApplication.exit(code)

    def shutdown(self):
        """On the way out: the television off (times saved), then mpv closed after its picture."""
        if self.shut_down:
            return
        self.shut_down = True
        if self.sentry is not None:
            self.sentry.stop()
        self.station.turn_off()
        if self.paragon_home is not None:
            self.paragon_home.stop()
        if self.transit is not None:
            self.transit.stop()
        video, self.video = self.video, None
        if video is not None and not video.release(QGuiApplication.processEvents):
            # mpv aborts if closed before its picture's GL context is freed; the process ends anyway.
            logging.getLogger("pr7tv").warning("mpv's picture wasn't released; leaving mpv to the exit")
            return
        if hasattr(self.player, "terminate"):
            self.player.terminate()

    # -- keys --------------------------------------------------------------------------------

    # -- the volume (Kodi's, not Paragon TV's) -----------------------------------------------
    def step_volume(self, steps):
        """Kodi's VolumeUp / VolumeDown (CApplication::OnAction): unmuted on the way, one step a press, nothing
        while the sound is passed through; the volume bar either way."""
        if not self.player.playing_passthrough():
            if self.muted:
                self.set_muted(False)
            self.set_volume(getattr(self.player, "kodi_volume", 100.0) + steps * VOLUME_STEP)
        self.show_volume_bar()

    def set_volume(self, percent, bar=False):
        """Kodi's volume, 0-100 (a percentage over 60 dB). bar: its volume bar, if the volume changed."""
        before = getattr(self.player, "kodi_volume", 100.0)
        percent = max(0.0, min(100.0, float(percent)))
        self.player.set_volume(percent)
        if bar and percent != before:
            self.show_volume_bar()
        return percent

    def set_muted(self, muted):
        self.muted = bool(muted)
        if hasattr(self.player, "set_mute"):
            self.player.set_mute(self.muted)

    def show_volume_bar(self):
        self.volume_bar_until = self.clock() + VOLUME_BAR_SECONDS

    def volume_bar_view(self):
        """DialogVolumeBar's label: Player.Volume ("%2.1f dB", Kodi's percentage over 60 dB), "Muted" at
        -60.0 dB (the skin's), "passed" while the sound is passed through."""
        if self.clock() >= self.volume_bar_until:
            return {"open": False}
        if self.player.playing_passthrough():
            return {"open": True, "label": "passed"}
        decibels = -60.0 * (1 - getattr(self.player, "kodi_volume", 100.0) / 100.0) + 0.0
        label = "%2.1f dB" % decibels
        return {"open": True, "label": "Muted" if "-60.0" in label else label.replace("-0.0", "0.0")}

    def volume_key(self, key, repeat=False):
        """Kodi's volume keys, before anything else sees them. True if it was one. A held key's repeats step at
        most every VOLUME_REPEAT seconds (the others are swallowed)."""
        if key in VOLUME_UP_KEYS or key in VOLUME_DOWN_KEYS:
            now = time.monotonic()
            if repeat and now - self._volume_stepped < VOLUME_REPEAT:
                return True
            self._volume_stepped = now
            self.step_volume(1 if key in VOLUME_UP_KEYS else -1)
            return True
        if key in MUTE_KEYS:
            self.set_muted(not self.muted)      # Kodi's ACTION_MUTE: ToggleMute, then the volume bar
            self.show_volume_bar()
            return True
        return False

    def keyboard_key(self, key, text):
        """A key while Kodi's on-screen keyboard is up: a real keyboard types into it (+ and - too: Kodi gives its
        keyboard the characters, not the volume), Backspace deletes, Escape cancels; the remote's arrows and OK
        work its keys (OK is Select: Return stays the remote's OK rather than Kodi's Enter)."""
        dialog = self.dialog
        if not dialog.open:
            return True
        if key == Qt.Key.Key_Backspace:
            dialog.backspace()
        elif key == Qt.Key.Key_Escape:
            self.after_dialog = (self.clock() + dialog.close_seconds, dialog.cancel() and None)
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right) + SELECT_KEYS:
            if key in SELECT_KEYS:
                if dialog.choose():
                    self.after_dialog = (self.clock() + dialog.close_seconds, dialog.done)
            else:
                {Qt.Key.Key_Up: dialog.up, Qt.Key.Key_Down: dialog.down, Qt.Key.Key_Left: dialog.left,
                 Qt.Key.Key_Right: dialog.right}[key]()
        elif text and text.isprintable():
            dialog.type(text)
        return True

    def show(self, name, value):
        """Set one of the screen's properties, only when it changed. Every redraw used to hand the screen everything
        again (a 1200-name folder too, eight times a second with a held key), and the screen's script engine
        stopped now and then to clear up after it: scrolling froze every 15 s or so (the owner, 2026-12-10)."""
        if name in self._shown and self._shown[name] == value:
            return
        self._shown[name] = copy.deepcopy(value)
        self.view.rootObject().setProperty(name, value)

    def redraw_soon(self):
        """Draw the screen as soon as the key at hand is done, not on the next 200 ms tick: a held key (the web
        remote's repeats every 125 ms) moved a list a row or two between redraws and it seemed to jump (the owner,
        2026-12-10). Kodi draws every frame."""
        if not self._redraw_queued:
            self._redraw_queued = True
            QTimer.singleShot(0, self._redraw_now)

    def _redraw_now(self):
        self._redraw_queued = False
        self.redraw()

    def key(self, key, text, repeat=False):
        """repeat: X's repeat of a held key (only the volume keys treat it differently)."""
        self.redraw_soon()
        tv = self.station.tv
        if key in POWER_KEYS and self.sentry is not None:
            self.close_sentry()                  # (then the home screen, as below)
        if key in POWER_KEYS:
            # a remote's power button (the owner, 2026-12-12): out of the channel to the home screen, as Kodi's
            # was; logind leaves USB power keys alone (system.remote_power), so it no longer shuts the box down
            if tv is not None and not tv.stopped:
                self.station.turn_off()
            return True
        if key == Qt.Key.Key_Back:
            # a remote's Back button (KEY_BACK: the owner's MELE dongle, 2026-12-12) is Kodi's Back, as Backspace is;
            # in the keyboard Backspace deletes a letter, and Back closes it (Kodi's VirtualKeyboard keymap)
            key = Qt.Key.Key_Escape if isinstance(self.dialog, Keyboard) else Qt.Key.Key_Backspace
        if isinstance(self.dialog, Keyboard) and key not in (Qt.Key.Key_VolumeUp, Qt.Key.Key_VolumeDown,
                                                              Qt.Key.Key_VolumeMute):
            return self.keyboard_key(key, text)
        if self.volume_key(key, repeat):
            return True
        if self.sentry is not None and self.dialog is None and self.sentry.view().get("open"):
            return self.sentry_key(key, text)
        if self.progress is not None and self.dialog is None:
            # Kodi's progress dialog: Cancel (focused) or Back cancels; nothing else gets through
            if key in SELECT_KEYS or key in BACK_KEYS:
                self.progress.cancel()
            return True
        tv = self.station.tv
        now = self.clock()
        if self.dialog and (tv is None or tv.stopped or self.state is None):
            return self.select_key(key)          # Paragon TV's error, with the television off
        if self.dialog is None and self.settings_window is not None:
            return self.settings_key(key)
        if self.dialog is None and self.transit is not None and self.transit.window is not None:
            return self.transit.window_key(key)      # Paragon Transit's speed dial window
        if self.dialog is None and self.addons_window is not None:
            return self.addons_key(key)
        if tv is None or tv.stopped or self.state is None:
            # the home screen (skin.paragon's Home window), up while the television is off
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Left):
                self.home.up()
                return True
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Right):
                self.home.down()
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                self.home_select()
                return True
            if key in (Qt.Key.Key_Escape, Qt.Key.Key_Q):
                self.quit()
                return True
            return False
        if self.dialog:
            return self.select_key(key)
        if self.browser:
            return self.browser_key(key)
        if self.playback and self.playback.open:
            return self.playback_key(key)
        if self.video_info.open:
            return self.video_info_key(key)
        if self.episodes:
            return self.episodes_key(key)
        if self.guide and self.guide.open:
            return self.guide_key(key)
        if self.sidebar.open or self.after_sidebar:
            return self.sidebar_key(key)
        if self.speed_dial.open:
            return self.speed_dial_key(key)
        pending = self.favorites.pending_channel()
        if pending:
            # a favorite show's pop-up: Select jumps to its channel, Back dismisses it (Overlay.onAction)
            if key in SELECT_KEYS:
                self.favorites.hide()
                if tv.set_channel(pending):
                    self.state.channel_changed(now)
                return True
            if key in BACK_KEYS:
                self.favorites.hide()
                return True
        before = tv.current
        if key in SIDEBAR_KEYS or (key == Qt.Key.Key_Left and self.state.info_until > now):
            self.open_sidebar()
            return True
        if key in (Qt.Key.Key_Up, Qt.Key.Key_PageUp):
            tv.channel_up()
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_PageDown):
            tv.channel_down()
        elif text and text.isdigit():
            jumped = tv.press_digit(int(text))
            if jumped:
                self.notify("Channel %d" % jumped, seconds=1.0, heading="Speed Dial %s" % text)
            self.state.digit_typed(now)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not tv.press_select():
                self.state.show_info(now)
            elif tv.current != before:
                self.state.channel_changed(now, typed=True)
                return True
        elif key == Qt.Key.Key_I:
            self.state.info_key(now)
        elif key == Qt.Key.Key_Left:
            # Overlay.handleLeftAction with the info hidden: Seek(seekBackward), the "Seek backward" setting
            # (the sidebar while the info is up is above)
            seek_by = getattr(self.player, "seek_by", None)
            if seek_by is not None:
                seek_by(seek_backward(self.station.config))
        elif key == Qt.Key.Key_Right:
            if not self.state.right(now):
                # Overlay.handleRightAction with the info hidden
                self.notify("Cannot skip forward on live TV", seconds=3.0)
        elif key in (Qt.Key.Key_Space, Qt.Key.Key_P):
            if self.player.is_paused():
                self.player.resume()
            else:
                self.player.pause()
        elif key == Qt.Key.Key_X:
            # Kodi's Stop: back from Special Programming, else the television off (Paragon TV's exit)
            if tv.preempting:
                self.return_from_on_demand()
            else:
                self.station.turn_off()
        elif key in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace):
            if self.state.info_until > now:
                self.state.hide_info()
            else:
                self.station.turn_off()
        elif key == Qt.Key.Key_Q:
            self.station.turn_off()
            self.quit()
        else:
            return False
        if tv.current != before:
            self.state.channel_changed(now)
        return True


STALL_SECONDS = 0.5           # the screen's thread held up this long is written to the log, with what it was doing


def watch_screen_thread(timer_ms=100, report=None, view=None, playing=lambda: False):
    """A watchdog for the thread that draws the screen and takes the keys: a timer on that thread beats every
    timer_ms; when it's late by STALL_SECONDS, another thread notes what the screen's thread is doing, and once it's
    free again the log says for how long and where ("screen held up 2.4 s in: ..."). For the owner's freezes
    (2026-12-10), which don't happen off the boxes. `kill -USR1` the app for every thread's stack (faulthandler)."""
    import faulthandler
    import signal
    import traceback
    log = logging.getLogger("pr7tv.watchdog")
    try:
        faulthandler.register(signal.SIGUSR1, all_threads=True)
    except (AttributeError, ValueError, RuntimeError):
        pass
    report = report or (lambda seconds, where: log.warning("screen held up %.1f s in:\n%s", seconds, where))
    # the picture: while something plays, frames come all the time; a gap means the drawing (the graphics, X, the
    # driver) was held up, which the screen's thread doesn't see
    frame = [time.monotonic()]
    if view is not None:
        view.frameSwapped.connect(lambda: frame.__setitem__(0, time.monotonic()), Qt.ConnectionType.DirectConnection)
    beat = [time.monotonic()]
    timer = QTimer()
    timer.timeout.connect(lambda: beat.__setitem__(0, time.monotonic()))
    timer.start(timer_ms)
    main_id = threading.main_thread().ident

    def watch():
        caught = None
        gap = None
        while True:
            time.sleep(timer_ms / 2000.0)
            if view is not None:
                quiet = time.monotonic() - frame[0]
                try:
                    moving = playing()
                except Exception:                  # noqa: BLE001 - the player between files
                    moving = False
                if quiet > 0.7 and moving:
                    gap = gap or (time.monotonic() - quiet)
                elif gap is not None and quiet < 0.2:
                    log.warning("picture held up %.1f s (frames stopped while playing; the screen's thread was free)",
                                time.monotonic() - gap)
                    gap = None
            late = time.monotonic() - beat[0] - timer_ms / 1000.0
            if late > STALL_SECONDS:
                if caught is None:
                    # (not `frame`: that name is the picture's above; as one name it stopped this thread at its
                    # first look, 0.0.67-0.0.78)
                    stack = sys._current_frames().get(main_id)
                    caught = (time.monotonic() - late, "".join(traceback.format_stack(stack)[-12:]) if stack else "?")
            elif caught is not None:
                report(time.monotonic() - caught[0], caught[1])
                caught = None
    threading.Thread(target=watch, name="screen watchdog", daemon=True).start()
    return timer

class FramePacing:
    """How smoothly the screen moves (the owner, 2026-12-11: "not as fluid as LibreELEC"): while something moves
    (frames coming at the screen's full rate), a frame that comes more than half a refresh late is a hitch. Once a
    minute with a second or more of movement, the log says how many frames moved and how many came late ("screen
    smoothness: ..."), and where the late frames' time went, on average: PR7-TV's own work between frames (keys, the
    app's timer, animations), preparing the scene, drawing it (of which the video), and waiting for the screen to
    take it. Video on its own (24-30 frames a second) isn't full rate and isn't counted."""

    EVERY = 60.0
    PARTS = ("gui", "sync", "render", "video", "swap")

    def __init__(self, refresh_hz=60.0, clock=time.monotonic, report=None, video_draw=lambda: 0.0):
        self.step = 1.0 / (refresh_hz if refresh_hz and refresh_hz > 1 else 60.0)
        self.clock = clock
        self.report = report or (lambda text: logging.getLogger("pr7tv.watchdog").info("%s", text))
        self.video_draw = video_draw
        self.last = None
        self.full_rate = False
        self.since = clock()
        self.marks = {}
        self.frames = self.late = 0
        self.worst = 0.0
        self.spent = dict.fromkeys(self.PARTS, 0.0)

    # the window's signals, in the order Qt gives them each frame
    def before_sync(self):
        self.marks = {"before_sync": self.clock()}

    def after_sync(self):
        self.marks["after_sync"] = self.clock()

    def before_render(self):
        self.marks["before_render"] = self.clock()

    def after_render(self):
        self.marks["after_render"] = self.clock()

    def _parts(self, now):
        m = self.marks
        if not all(k in m for k in ("before_sync", "after_sync", "before_render", "after_render")):
            return None
        return {"gui": m["before_sync"] - self.last, "sync": m["after_sync"] - m["before_sync"],
                "render": m["after_render"] - m["before_render"], "video": self.video_draw() or 0.0,
                "swap": now - m["after_render"]}

    def frame(self):
        now = self.clock()
        if self.last is not None:
            gap = now - self.last
            if self.full_rate and gap < 0.25:            # moving: this frame should have come one refresh on
                self.frames += 1
                if gap > self.step * 1.5:
                    self.late += 1
                    self.worst = max(self.worst, gap)
                    parts = self._parts(now)
                    if parts:
                        for name in self.PARTS:
                            self.spent[name] += max(0.0, parts[name])
            self.full_rate = gap < self.step * 1.25
        self.last = now
        self.marks = {}
        if now - self.since >= self.EVERY:
            if self.frames * self.step >= 1.0:
                where = ""
                if self.late:
                    ms = {name: round(1000 * self.spent[name] / self.late) for name in self.PARTS}
                    where = ("; late frames, on average: PR7-TV %(gui)d ms, preparing %(sync)d ms, drawing %(render)d"
                             " ms (video %(video)d ms), waiting for the screen %(swap)d ms" % ms)
                self.report("screen smoothness: %d frames while moving in the last %d s, %d late (%.1f%%)%s%s"
                            % (self.frames, round(now - self.since), self.late, 100.0 * self.late / self.frames,
                               ", the worst %d ms" % round(self.worst * 1000) if self.late else "", where))
            self.since = now
            self.frames = self.late = 0
            self.worst = 0.0
            self.spent = dict.fromkeys(self.PARTS, 0.0)


def watch_frame_pacing(view, video=lambda: None):
    """FramePacing on the window's frames (on the thread that draws them); and, once, what draws them: the OpenGL
    driver ("llvmpipe" would be the processor drawing, not the graphics chip)."""
    log = logging.getLogger("pr7tv.watchdog")
    screen = view.screen() or QGuiApplication.primaryScreen()
    pacing = FramePacing(screen.refreshRate() if screen else 60.0,
                         video_draw=lambda: getattr(video(), "last_draw", 0.0))
    direct = Qt.ConnectionType.DirectConnection
    view.beforeSynchronizing.connect(pacing.before_sync, direct)
    view.afterSynchronizing.connect(pacing.after_sync, direct)
    view.beforeRendering.connect(pacing.before_render, direct)
    view.afterRendering.connect(pacing.after_render, direct)
    view.frameSwapped.connect(pacing.frame, direct)
    log.info("screen: %.2f Hz", 1.0 / pacing.step)

    def which_driver():
        view.afterRendering.disconnect(which_driver)
        try:
            from PySide6.QtGui import QOpenGLContext
            context = QOpenGLContext.currentContext()
            functions = context.functions() if context else None
            if functions is not None:
                log.info("screen: drawn by %s (OpenGL %s)", functions.glGetString(0x1F01), functions.glGetString(0x1F02))
        except Exception as error:                     # noqa: BLE001 - only a log line
            log.info("screen: couldn't ask which driver draws it: %s", error)
    view.afterRendering.connect(which_driver, direct)
    pacing.which_driver = which_driver                 # (kept: a Python slot isn't held by the connection)
    return pacing


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pr7tv", description="Paragon PR7-TV")
    parser.add_argument("--data", required=True, help="the Paragon TV data folder (with pr7tv.json)")
    parser.add_argument("--windowed", action="store_true")
    parser.add_argument("--no-video", action="store_true", help="no mpv: channels keep time with no picture")
    parser.add_argument("--no-schedule", action="store_true", help="don't carry out the day plan (for trying it out)")
    parser.add_argument("--start-off", action="store_true", help="start with the television off (the day plan or "
                        "the remote turns it on)")
    parser.add_argument("--audio-device", default=None, help="mpv's sound output, e.g. alsa/hdmi:CARD=PCH,DEV=0")
    parser.add_argument("--paragon-home", action="store_true",
                        help="run Paragon Home here (on a standalone box: when its settings are there)")
    parser.add_argument("--transit", action="store_true",
                        help="Paragon Transit here (on a standalone box: always; its service when it's switched on)")
    parser.add_argument("--restart-when", default=None, metavar="FILE",
                        help="end with exit code %d once the television is off while FILE exists" % RESTART_CODE)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    from ..system import DATA, STORAGE, xstart
    if os.environ.get("DISPLAY") and os.path.realpath(args.data) == os.path.realpath(DATA) and not args.windowed:
        xstart.main()      # the standalone box: the screen locked to 1920x1080 at 60 Hz before the window opens
    video = not args.no_video
    if video:
        try:
            import mpv  # noqa: F401  (python-mpv; needs libmpv2)
            from .video import prepare_qt
            prepare_qt()
        except (ImportError, OSError) as error:
            logging.getLogger("pr7tv").error("no video: mpv can't load (%s); install libmpv2 and python-mpv", error)
            video = False
    qt = QGuiApplication(sys.argv[:1])
    from .paragon_home import configured, switched_off
    standalone = os.path.realpath(args.data) == os.path.realpath(DATA)
    nas = None
    if standalone:
        # the server the channels play from: its shares off while it's down, looked at before anything here
        # touches them (nas_watch.py; with it off, every look waited on it, and Paragon Home on the screen's thread)
        from ..system import nas_watch
        nas = nas_watch.NasWatch(nas_watch.mounts()).start()
    app = App(args.data, windowed=args.windowed, video=video, schedule=not args.no_schedule,
              audio_device=args.audio_device or None, restart_when=args.restart_when,
              paragon_home=args.paragon_home or (standalone and configured(STORAGE) and not switched_off(STORAGE)))
    app.home_storage = STORAGE
    from .transit import TransitLink
    if standalone or args.transit:
        # Paragon Transit: its speed dial on the home menu; its service (network watch, alerts) when switched on
        app.transit = TransitLink(app, storage=STORAGE)
    qt.aboutToQuit.connect(app.shutdown)
    if nas is not None:
        app.nas_watch = nas
        nas.notify = app.notes_from_thread.append
        for server in sorted(nas.down):
            nas.notify("The server %s isn't answering: channels that play from it are off until it's back" % server)
    if standalone and not args.windowed and os.environ.get("DISPLAY"):
        # a TV switched on (or to this input) after the box started: its screen, the mode, the window on it
        watch = xstart.Watch()
        timer = QTimer()
        timer.timeout.connect(lambda: (watch.tick(), app.fit_window()))
        timer.start(3000)
        app.timers.append(timer)
    app.timers.append(watch_screen_thread(view=app.view, playing=lambda: bool(app.player.path)
                                          and not app.player.is_paused()))
    app.pacing = watch_frame_pacing(app.view, lambda: app.video)
    if standalone:
        # Kodi's web API, the part Paragon Sentry on another box asks (port 8080): what's on, the box, pictures
        from .. import __version__
        from ..channel99 import recent as recent_lib
        from ..sentry import api as sentry_api
        station = app.station
        added = recent_lib.Added(station.data_dir)
        app.sentry_api = sentry_api.KodiApi(
            library_items=lambda: station.library.items, local_path=station.local_path,
            added=lambda: added.update(station.library.items, station.local_path),
            roots=[mount.local for mounts in station.sources.values() for mount in mounts] + [station.data_dir],
            version="PR7-TV-%s" % __version__,
            # what Paragon Transit on another box asks of this one: a reboot after a copy, its notices
            reboot=lambda: subprocess.Popen(["systemctl", "reboot"]),
            volume=lambda: (getattr(app.player, "kodi_volume", 100), app.muted),
            notify=lambda heading, message, image, seconds: app.remote_notes.append(
                (heading, message, seconds, TransitLink.icon(image, default=None))))
        app.sentry_server = sentry_api.serve(app.sentry_api)
        # Kodi's EventServer (UDP 9777): Transit's "Reload the skin" sends ReloadSkin() there. PR7-TV has no skin to
        # reload (its screens are its own), so the builtin is only written to the log; Transit's "Skin reloaded"
        # notice follows over JSON-RPC as it did with Kodi.
        app.event_server = sentry_api.serve_events(
            lambda builtin: logging.getLogger("pr7tv").info("EventServer: %s (nothing to do on PR7-TV)", builtin))
        from ..system import power_keys, remote_power
        remote_power.ensure()          # a USB remote's power button: to PR7-TV, not a shutdown (from the next reboot)
        # and at once, whatever udev made of that: logind leaves the power keys to PR7-TV while it runs, and the
        # box's own power button still shuts it down (the master, 2026-12-12: the rule alone didn't stop it)
        app.power_keys = power_keys.take_over()
    if not args.start_off and app.plan_has_it_on():
        app.turn_on()
    return qt.exec()


NO_CHANNELS = ("Unable to populate channels. Please verify that you have scraped media in your library and that you "
               "have properly configured channels.")       # Paragon TV's string 30038


def _error_flow(text):
    yield ("ok", "Error", text)


def _ok_flow(heading, text):
    yield ("ok", heading, text)


def _now(timestamp):
    import datetime
    return datetime.datetime.fromtimestamp(timestamp)
