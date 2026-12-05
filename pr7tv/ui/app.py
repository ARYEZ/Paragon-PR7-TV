"""PR7-TV's window: the station, the overlay, the remote's keys. Qt starts here.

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
from PySide6.QtGui import QFontDatabase, QGuiApplication, QKeyEvent
from PySide6.QtQuick import QQuickView

from ..engine.station import Station
from ..engine.tv import Player
from .state import ScreenState

HERE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(HERE, "media") + os.sep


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
    def __init__(self, data_dir, windowed=False, clock=time.time):
        self.clock = clock
        self.player = StandInPlayer(clock)
        self.station = Station(data_dir, self.player, clock=clock)
        self.state = None
        self.view = QQuickView()
        self.view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        font_id = QFontDatabase.addApplicationFont(os.path.join(HERE, "fonts", "BebasNeue-Regular.ttf"))
        families = QFontDatabase.applicationFontFamilies(font_id)
        self.view.setSource(QUrl.fromLocalFile(os.path.join(HERE, "qml", "Main.qml")))
        root = self.view.rootObject()
        root.setProperty("media", QUrl.fromLocalFile(MEDIA).toString())
        if families:
            root.setProperty("fontFamily", families[0])
        self.remote = Remote(self)
        self.view.installEventFilter(self.remote)
        self.timers = []
        for ms, fn in ((200, self.redraw), (2000, self.tv_tick), (10000, self.station.tick)):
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
        self.player.length_of = self._length_of
        logos = os.path.join(self.station.data_dir, "logos")
        self.state = ScreenState(tv, self.station.config, logos, os.path.join(MEDIA, "icon.png"),
                                 local_path=self._local_path, artist_of=self._artist_of)
        self.state.channel_changed(self.clock())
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
        self.view.rootObject().setProperty("view", view)

    # -- keys --------------------------------------------------------------------------------

    def key(self, key, text):
        tv = self.station.tv
        now = self.clock()
        if tv is None or tv.stopped or self.state is None:
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                self.turn_on()
                return True
            if key in (Qt.Key.Key_Escape, Qt.Key.Key_Q):
                QGuiApplication.quit()
                return True
            return False
        before = tv.current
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
            QGuiApplication.quit()
        else:
            return False
        if tv.current != before:
            self.state.channel_changed(now)
        return True


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pr7tv", description="Paragon PR7-TV")
    parser.add_argument("--data", required=True, help="the Paragon TV data folder (with pr7tv.json)")
    parser.add_argument("--windowed", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    qt = QGuiApplication(sys.argv[:1])
    app = App(args.data, windowed=args.windowed)
    app.turn_on()
    return qt.exec()
