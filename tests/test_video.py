"""The mpv player: files open once the picture can be drawn, mpv's reports reach the television on its
own thread and only about the file playing now, positions, pause, volume. mpv itself is stood in for
here (its events are fed in as mpv sends them); tests/test_ui.py runs the real one when it's installed."""

import pytest

from pr7tv.engine.channel import MODE_REALTIME, Channel
from pr7tv.engine.config import PtvConfig
from pr7tv.engine.playlist import Playlist, PlaylistItem
from pr7tv.engine.tv import Television
from pr7tv.ui.video import MpvPlayer


class Event:
    def __init__(self, **data):
        self.data = data

    def as_dict(self):
        return self.data


class FakeMPV:
    """Just enough of python-mpv's MPV: options, properties, commands, the event callback."""

    def __init__(self, log_handler=None, loglevel=None, **options):
        object.__setattr__(self, "options", dict(options))
        object.__setattr__(self, "props", {})
        object.__setattr__(self, "loaded", [])
        object.__setattr__(self, "commands", [])
        object.__setattr__(self, "callback", None)
        object.__setattr__(self, "entry", 0)

    def __setitem__(self, name, value):
        self.options[name] = value

    def __setattr__(self, name, value):
        self.props[name] = value

    def register_event_callback(self, callback):
        object.__setattr__(self, "callback", callback)

    def loadfile(self, path):
        self.loaded.append((path, self.options.get("start")))

    def command(self, *args):
        self.commands.append(args)

    def _get_property(self, name):
        return self.props.get(name)

    def terminate(self):
        self.commands.append(("terminate",))

    # what mpv's own thread would send
    def start_file(self):
        object.__setattr__(self, "entry", self.entry + 1)
        self.callback(Event(event=b"start-file", playlist_entry_id=self.entry))

    def end_file(self, reason, entry=None):
        self.callback(Event(event=b"end-file", reason=reason,
                            playlist_entry_id=self.entry if entry is None else entry))


class FakeModule:
    MPV = FakeMPV


def player():
    p = MpvPlayer(locate=lambda path: path.replace("nfs://server/", "/mnt/"), mpv_module=FakeModule)
    p.ended, p.failed = [], []
    p.on_ended = lambda: p.ended.append(p.mpv.loaded[-1][0])
    p.on_failed = lambda: p.failed.append(p.mpv.loaded[-1][0])
    return p


def test_files_wait_for_the_picture_then_open_where_asked():
    p = player()
    p.play("nfs://server/a.mkv", 125.5)
    assert p.mpv.loaded == [] and p.is_playing() and p.position() == 125.5
    p.attach()
    assert p.mpv.loaded == [("/mnt/a.mkv", "125.500")]
    assert p.mpv.options["vo"] == "libmpv" and p.mpv.options["hr_seek"] == "yes"


def test_the_end_reaches_the_television_on_its_own_thread():
    p = player()
    p.attach()
    p.play("nfs://server/a.mkv")
    p.mpv.start_file()
    p.mpv.end_file(b"eof")
    assert p.ended == [] and p.is_playing()          # not yet: mpv's thread only queues it
    p.check_end()
    assert p.ended == ["/mnt/a.mkv"] and not p.is_playing()


def test_a_replaced_file_ending_is_not_the_new_one_ending():
    p = player()
    p.attach()
    p.play("nfs://server/a.mkv")
    p.mpv.start_file()
    p.play("nfs://server/b.mkv")                       # a channel change...
    p.mpv.end_file(b"eof")                              # ... just as a.mkv reached its end
    p.mpv.start_file()
    p.mpv.end_file(b"stop", entry=1)                    # and mpv's own "stopped" for the replaced file
    p.check_end()
    assert p.ended == [] and p.failed == [] and p.is_playing()
    p.mpv.end_file(b"eof")
    p.check_end()
    assert p.ended == ["/mnt/b.mkv"]


def test_an_old_file_ending_late_is_not_the_new_one_ending():
    p = player()
    p.attach()
    p.play("nfs://server/a.mkv")
    p.mpv.start_file()
    p.play("nfs://server/b.mkv")
    p.mpv.start_file()                                  # mpv is already on b.mkv ...
    p.mpv.end_file(b"eof", entry=1)                     # ... when a.mkv's end comes through
    p.check_end()
    assert p.ended == [] and p.is_playing()


def test_a_file_that_cant_play_fails():
    p = player()
    p.attach()
    p.play("nfs://server/broken.mkv")
    p.mpv.start_file()
    p.mpv.end_file(b"error")
    p.check_end()
    assert p.failed == ["/mnt/broken.mkv"] and not p.is_playing()


def test_stopping_between_files_keeps_the_count_right():
    p = player()
    p.attach()
    for name in ("a", "b", "c"):
        p.play("nfs://server/%s.mkv" % name, 10)
        p.mpv.start_file()
        p.mpv.props["time-pos"] = 11.5
        assert p.position() == 11.5
        p.stop()
        assert p.position() is None and not p.is_playing()
        p.mpv.end_file(b"stop")
    p.play("nfs://server/d.mkv", 30)
    assert p.position() == 30                             # still opening: where it was asked to start
    p.mpv.start_file()
    p.mpv.props["time-pos"] = 30.25
    assert p.position() == 30.25
    p.mpv.end_file(b"eof")
    p.check_end()
    assert p.ended == ["/mnt/d.mkv"]


def test_an_end_after_stop_is_dropped():
    p = player()
    p.attach()
    p.play("nfs://server/a.mkv")
    p.mpv.start_file()
    p.mpv.end_file(b"eof")
    p.stop()
    p.check_end()
    assert p.ended == []


def test_pause_resume_and_volume():
    p = player()
    p.attach()
    p.pause()
    assert not p.is_paused()                              # nothing playing
    p.play("nfs://server/a.mkv")
    p.pause()
    assert p.is_paused() and p.mpv.props["pause"] is True
    p.resume()
    assert not p.is_paused() and p.mpv.props["pause"] is False
    p.pause()
    p.play("nfs://server/b.mkv")                       # a channel change while paused plays
    assert p.mpv.props["pause"] is False and not p.is_paused()
    p.set_volume(140)
    assert p.mpv.props["volume"] == 100


def test_unmapped_files_go_to_mpv_as_they_are():
    p = MpvPlayer(locate=lambda path: None, mpv_module=FakeModule)
    p.attach()
    p.play("smb://x/a.mkv")
    assert p.mpv.loaded[-1][0] == "smb://x/a.mkv"


def test_the_television_moves_on_when_mpv_reaches_the_end():
    p = player()
    items = [PlaylistItem(100, "nfs://server/ep%d.mkv" % i) for i in range(3)]
    channel = Channel(1, Playlist(items))
    channel.isValid, channel.mode, channel.totalTimePlayed = True, MODE_REALTIME, 130
    clock = [1000.0]
    tv = Television([channel], p, PtvConfig({}, {"CurrentChannel": "1"}), clock=lambda: clock[0])
    tv.start(time_started=clock[0], force_reset=False)
    p.attach()
    assert p.mpv.loaded == [("/mnt/ep1.mkv", "30.000")]  # 130 s in: the second item, 30 s in
    p.mpv.start_file()
    p.mpv.end_file(b"eof")
    p.check_end()
    assert p.mpv.loaded[-1] == ("/mnt/ep2.mkv", "0.000") and tv.playing_index == 2
    p.mpv.start_file()
    p.mpv.end_file(b"error")
    p.check_end()
    assert tv.died
    opened = len(p.mpv.loaded)
    assert tv.tick() and len(p.mpv.loaded) == opened + 1     # Paragon TV's skip: the next item


def test_real_mpv_loads():
    try:
        import mpv
    except (ImportError, OSError):            # python-mpv raises OSError when libmpv isn't there
        pytest.skip("python-mpv or libmpv isn't installed")
    p = MpvPlayer(audio=False)
    assert p.mpv_module is mpv and p.mpv.mpv_version.startswith("mpv")
    p.terminate()


def _english_locale(tmp_path):
    """Environment for a real language locale (C.UTF-8 doesn't count: libmpv accepts it): en_US.UTF-8 if
    the system has it, else one made into tmp_path with localedef; None if neither works."""
    import shutil
    import subprocess
    listed = subprocess.run(["locale", "-a"], capture_output=True, text=True).stdout.lower().split()
    if "en_us.utf8" in listed or "en_us.utf-8" in listed:
        return {"LC_ALL": "en_US.UTF-8", "LANG": "en_US.UTF-8"}
    if shutil.which("localedef"):
        made = subprocess.run(["localedef", "-i", "en_US", "-f", "UTF-8", str(tmp_path / "en_US.UTF-8")],
                              capture_output=True)
        if made.returncode == 0:
            return {"LC_ALL": "en_US.UTF-8", "LANG": "en_US.UTF-8", "LOCPATH": str(tmp_path)}
    return None


def test_mpv_starts_after_qt_with_the_systems_locale(tmp_path):
    """The owner's PC: python-mpv sets LC_NUMERIC to C on import, Qt puts the system's back, and libmpv
    then refused to start ("Non-C locale detected") and python-mpv crashed."""
    import os
    import subprocess
    import sys
    try:
        import mpv  # noqa: F401
    except (ImportError, OSError):
        pytest.skip("python-mpv or libmpv isn't installed")
    pytest.importorskip("PySide6.QtGui")
    english = _english_locale(tmp_path)
    if english is None:
        pytest.skip("no en_US locale to test with")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = ("import sys; sys.path.insert(0, %r)\n"
            "import mpv\n"                                   # before Qt, as python -m pr7tv does
            "from PySide6.QtGui import QGuiApplication\n"
            "app = QGuiApplication([])\n"
            "from pr7tv.ui.video import MpvPlayer\n"
            "MpvPlayer(audio=False).terminate()\n"
            "print('STARTED')\n" % root)
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", **english)
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=60)
    assert "STARTED" in run.stdout, run.stdout + run.stderr


def test_h265_is_never_decoded():
    """The owner's rule: an H.265 file counts as one that won't play; the channel moves on."""
    p = player()
    p.attach()
    p.play("nfs://server/x265.mkv")
    p.mpv.start_file()
    p.mpv.props["current-tracks/video/codec"] = "hevc"
    p.check_end()
    assert p.failed == ["/mnt/x265.mkv"] and not p.is_playing() and ("stop",) in p.mpv.commands
    p.play("nfs://server/b.mkv")
    p.mpv.start_file()
    p.mpv.props["current-tracks/video/codec"] = "h264"
    p.check_end()
    assert p.failed == ["/mnt/x265.mkv"] and p.is_playing()


def test_english_audio_first(tmp_path):
    """mpv takes an English audio track over the file's default one (the owner, 2026-12-10: "always choose English");
    checked with real libmpv on a file whose default track is German, when ffmpeg is there to make one."""
    import shutil
    import subprocess
    p = MpvPlayer(locate=lambda path: path, mpv_module=FakeModule)
    assert p.mpv.options["alang"] == "en,eng,english"
    try:
        import mpv
    except (ImportError, OSError):
        pytest.skip("python-mpv or libmpv isn't installed")
    if not shutil.which("ffmpeg"):
        pytest.skip("no ffmpeg to make a two-language file")
    film = str(tmp_path / "two.mkv")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=300:d=2", "-f", "lavfi",
                    "-i", "sine=f=600:d=2", "-map", "0", "-map", "1", "-c:a", "libvorbis",
                    "-metadata:s:a:0", "language=ger", "-metadata:s:a:1", "language=eng",
                    "-disposition:a:0", "default", "-disposition:a:1", "0", film], check=True)
    import time
    from pr7tv.ui.video import AUDIO_LANGUAGES
    chosen = {}
    for alang in ("", AUDIO_LANGUAGES):
        options = dict(vo="null", ao="null", config=False, pause=True)
        if alang:
            options["alang"] = alang
        player = mpv.MPV(**options)
        player.play(film)
        for _ in range(100):
            time.sleep(0.05)
            picked = [t for t in (player.track_list or []) if t.get("type") == "audio" and t.get("selected")]
            if picked:
                chosen[alang] = picked[0].get("lang")
                break
        player.terminate()
    assert chosen == {"": "ger", AUDIO_LANGUAGES: "eng"}, chosen
