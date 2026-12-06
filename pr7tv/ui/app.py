"""PR7-TV's window: the station, the overlay and guide, the remote's keys. Qt starts here.

    python -m pr7tv --data FOLDER [--windowed]

FOLDER is a Paragon TV data folder (a box's userdata/addon_data/script.paragontv
copied as it is) with pr7tv.json saying where the media is mounted (see
engine/station.py). Until the video engine is chosen the picture is a stand-in
that keeps every channel moving in time (no video, no sound); the overlay,
keys, channels and day plan are the real ones.
"""

import argparse
import logging
import os
import sys
import time

from PySide6.QtCore import QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QFontDatabase, QGuiApplication, QKeyEvent
from PySide6.QtQuick import QQuickView

from ..engine.station import Station
from ..engine.tv import Player
from .guide import Guide, tune_in_note
from .fonts import font_path, metrics
from .state import COMING_UP_CHECK, ScreenState

HERE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(HERE, "media") + os.sep
NOTE_SECONDS = 7.0     # Paragon TV's notification time for "Tune in at ..."


class StandInPlayer(Player):
    """Plays nothing, but keeps time like a player: items "end" when their length is up."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.path = None
        self.start = 0.0
        self.since = 0.0
        self.paused_at = None
        self.length_of = lambda path: 0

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
            return self.app.key(event.key(), event.text())
        return False


class App:
    def __init__(self, data_dir, windowed=False, clock=time.time, video=False, schedule=True):
        """video: play with mpv (prepare_qt() must have run before the QGuiApplication); else the
        stand-in, which keeps time with no picture. schedule: carry out the day plan."""
        self.clock = clock
        if video:
            from .video import MpvPlayer
            self.player = MpvPlayer(locate=lambda path: self._local_path(path))
        else:
            self.player = StandInPlayer(clock)
        self.video = None
        self.shut_down = False
        self.station = Station(data_dir, self.player, clock=clock)
        self.state = None
        self.guide = None
        self.note = None
        self.note_until = 0.0
        self.view = QQuickView()
        self.view.setColor(QColor("black"))
        self.view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        font = font_path(data_dir)          # the box's Bebas Neue if it was copied in, else ours
        families = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(font))
        self.view.rootContext().setContextProperty("kodiFont", metrics(font))
        self.view.setSource(QUrl.fromLocalFile(os.path.join(HERE, "qml", "Main.qml")))
        root = self.view.rootObject()
        root.setProperty("media", QUrl.fromLocalFile(MEDIA).toString())
        if families:
            root.setProperty("fontFamily", families[0])
        if video:
            from .video import attach_video
            root.setProperty("video", True)            # see-through: the picture is under the scene
            self.video = attach_video(self.view, self.player)
        self.remote = Remote(self)
        self.view.installEventFilter(self.remote)
        self.timers = []
        jobs = [(200, self.redraw), (2000, self.tv_tick)] + ([(10000, self.station.tick)] if schedule else [])
        for ms, fn in jobs:
            timer = QTimer()
            timer.timeout.connect(fn)
            timer.start(ms)
            self.timers.append(timer)
        if windowed:
            self.view.resize(1280, 720)
            self.view.show()
        else:
            self.view.showFullScreen()

    # -- the station ------------------------------------------------------------------------

    def turn_on(self):
        if not self.station.turn_on():
            return False
        tv = self.station.tv
        if isinstance(self.player, StandInPlayer):
            self.player.length_of = self._length_of
        logos = os.path.join(self.station.data_dir, "logos")
        self.state = ScreenState(tv, self.station.config, logos, os.path.join(MEDIA, "icon.png"),
                                 local_path=self._local_path, artist_of=self._artist_of)
        self.state.channel_changed(self.clock())
        # Paragon TV's guide logo when a channel has none: resources/images/Default.png, which it
        # doesn't ship (so nothing is drawn); kept as a name that doesn't exist.
        self.guide = Guide(tv, self.station.config, logos, clock=self.clock, local_path=self._local_path,
                           default_logo=os.path.join(MEDIA, "Default.png"))
        return True

    def _length_of(self, path):
        tv = self.station.tv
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

    def tv_tick(self):
        self.player.check_end()
        tv = self.station.tv
        if tv and not tv.stopped and not tv.tick():
            self.station.turn_off()

    def redraw(self):
        self.player.check_end()
        tv = self.station.tv
        if self.state is None or tv is None or tv is not self.state.tv:
            if tv is not None and not tv.stopped:
                self.state = None
                self.turn_on()
            view = {"on": False}
        else:
            view = self.state.view(self.clock())
        root = self.view.rootObject()
        root.setProperty("view", view)
        guide = self.guide
        if guide and guide.open and (tv is None or tv.stopped or guide.tv is not tv):
            self.close_guide()
        root.setProperty("guide", guide.view() if guide and guide.open else {"open": False})
        if self.note and self.clock() >= self.note_until:
            self.note = None
        root.setProperty("note", self.note)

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
                    self.note = tune_in_note(result)
                    self.note_until = now + NOTE_SECONDS
        elif key in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace, Qt.Key.Key_G, Qt.Key.Key_X):
            self.close_guide()
        return True

    def quit(self):
        self.shutdown()            # while the window is still up
        QGuiApplication.quit()

    def shutdown(self):
        """On the way out: the television off (times saved), then mpv closed after its picture."""
        if self.shut_down:
            return
        self.shut_down = True
        self.station.turn_off()
        video, self.video = self.video, None
        if video is not None and not video.release(QGuiApplication.processEvents):
            # mpv aborts if closed before its picture's GL context is freed; the process ends anyway.
            logging.getLogger("pr7tv").warning("mpv's picture wasn't released; leaving mpv to the exit")
            return
        if hasattr(self.player, "terminate"):
            self.player.terminate()

    # -- keys --------------------------------------------------------------------------------

    def key(self, key, text):
        tv = self.station.tv
        now = self.clock()
        if tv is None or tv.stopped or self.state is None:
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                self.turn_on()
                return True
            if key in (Qt.Key.Key_Escape, Qt.Key.Key_Q):
                self.quit()
                return True
            return False
        if self.guide and self.guide.open:
            return self.guide_key(key)
        before = tv.current
        if key == Qt.Key.Key_G:
            self.open_guide()
            return True
        if key in (Qt.Key.Key_Up, Qt.Key.Key_PageUp):
            tv.channel_up()
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_PageDown):
            tv.channel_down()
        elif text and text.isdigit():
            tv.press_digit(int(text))
            self.state.digit_typed(now)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not tv.press_select():
                self.state.show_info(now)
            elif tv.current != before:
                self.state.channel_changed(now, typed=True)
                return True
        elif key == Qt.Key.Key_I:
            self.state.info_key(now)
        elif key == Qt.Key.Key_Right:
            self.state.right(now)
        elif key in (Qt.Key.Key_Space, Qt.Key.Key_P):
            if self.player.is_paused():
                self.player.resume()
            else:
                self.player.pause()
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


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pr7tv", description="Paragon PR7-TV")
    parser.add_argument("--data", required=True, help="the Paragon TV data folder (with pr7tv.json)")
    parser.add_argument("--windowed", action="store_true")
    parser.add_argument("--no-video", action="store_true", help="no mpv: channels keep time with no picture")
    parser.add_argument("--no-schedule", action="store_true", help="don't carry out the day plan (for trying it out)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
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
    app = App(args.data, windowed=args.windowed, video=video, schedule=not args.no_schedule)
    qt.aboutToQuit.connect(app.shutdown)
    app.turn_on()
    return qt.exec()
