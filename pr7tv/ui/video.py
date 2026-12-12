"""The picture: mpv (libmpv), drawn into the Qt Quick scene under the overlay and guide.

mpv was chosen by the video test (tools/video_test.py): on the owner's PR7-OS
computer it put the picture up faster on a channel change (0.18 s against Qt
Multimedia's 0.48 s), left less black between shows (0.11 s against 0.41 s) and
always started at the right moment (Qt Multimedia once started minutes early).

- `MpvPlayer` is the engine's Player: play(file, start), stop, pause, position,
  and on_ended / on_failed. mpv reports from its own thread; those reports wait
  in a queue until the app's timer calls check_end() on the Qt thread, where the
  television runs, and a report about a file that has since been replaced is
  dropped (an old file's end must not move the new channel on).
- `attach_video(window, player)` has mpv draw each frame straight into the Qt
  Quick window through mpv's OpenGL render API, before the scene (overlay,
  guide) is drawn over it. Qt Quick has to draw with OpenGL and on one thread
  (QSG_RENDER_LOOP=basic, set by prepare_qt()): with Qt's render thread, the
  Python drawing call and the Qt thread can wait on each other for good. (A
  QQuickFramebufferObject item was tried first: PySide and Qt both freed its
  framebuffer.)
- Files play from where the media is mounted here (`locate`: Paragon TV's
  recorded address -> this machine's path).
"""

import collections
import ctypes
import ctypes.util
import locale
import logging
import os
import time

from ..engine.tv import Player

log = logging.getLogger("pr7tv.video")

NEVER_DECODED = {"hevc", "h265"}     # the owner's boxes can't (2026-12-07): skipped as files that won't play


def prepare_qt():
    """Before the QGuiApplication: Qt Quick draws with OpenGL, on the Qt thread (and on X11 through
    EGL, which mpv's VA-API hardware decoding needs to hand its pictures to OpenGL)."""
    os.environ.setdefault("QSG_RENDER_LOOP", "basic")
    os.environ.setdefault("QT_XCB_GL_INTEGRATION", "xcb_egl")
    from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.OpenGL)


def _native_display():
    """A connection to the display server, for mpv's hardware decoding (VA-API) to share pictures with OpenGL."""
    try:
        if os.environ.get("WAYLAND_DISPLAY"):
            lib = ctypes.CDLL(ctypes.util.find_library("wayland-client") or "libwayland-client.so.0")
            lib.wl_display_connect.restype = ctypes.c_void_p
            lib.wl_display_connect.argtypes = [ctypes.c_char_p]
            handle = lib.wl_display_connect(None)
            if handle:
                return {"wl_display": handle}
        if os.environ.get("DISPLAY"):
            lib = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
            lib.XOpenDisplay.restype = ctypes.c_void_p
            lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
            handle = lib.XOpenDisplay(None)
            if handle:
                return {"x11_display": handle}
    except OSError as error:
        log.info("no display connection for hardware decoding: %s", error)
    return {}


AUDIO_LANGUAGES = "en,eng,english"     # mpv's alang: the language tags English tracks carry

class MpvPlayer(Player):
    def __init__(self, locate=lambda path: path, hwdec="auto-safe", audio=True, mpv_module=None, audio_device=None):
        if mpv_module is None:
            import mpv as mpv_module
        self.mpv_module = mpv_module
        self.locate = locate
        self._events = collections.deque()     # (what, which file) from mpv's thread
        self._request = 0       # play / stop calls (Qt thread)
        self._opened = 0        # files handed to mpv (Qt thread) ...
        self._opened_for = -1   # ... the newest for this request
        self._started = 0       # files mpv has started on (mpv's thread)
        self._entry = None      # mpv's playlist entry of the newest started file
        self.path = None        # the recorded file playing (None: nothing)
        self.start = 0.0
        self.paused = False
        self.ready = False      # the picture's drawing context is there: files can open
        self._pending = None
        self.hwdec_reported = False
        self.kodi_volume = 100          # Kodi's volume, as last set (set_volume)
        self._codec_checked = -1        # the opened file whose video codec has been checked
        # video_timing_offset=0: frames are drawn when Qt draws, not waited for (libmpv's advice when
        # render() doesn't block for the frame's time, which would stall the Qt thread).
        # audio_fallback_to_null: with no sound device (the TV's audio off, HDMI unplugged) mpv would end
        # every file as failed and the television would skip them and go off; Kodi played on silently.
        # alang: English audio first, whatever the file marks as its default track (the owner, 2026-12-10: "always
        # choose English"; Kodi's "preferred audio language"). A file with no English track keeps its default.
        options = dict(vo="libmpv", video_timing_offset=0, hwdec=hwdec, hr_seek="yes", keep_open="no", idle="yes",
                       audio_fallback_to_null="yes", input_default_bindings=False, input_vo_keyboard=False,
                       osc=False, alang=AUDIO_LANGUAGES)
        if not audio:
            options["ao"] = "null"
        elif audio_device:
            options["audio_device"] = audio_device      # the standalone box's (pr7tv.system.audio)
        # libmpv won't start unless numbers are read the "C" way (it says "Non-C locale detected" and
        # python-mpv then crashes). python-mpv sets that when imported, but Qt sets the system's locale
        # again when the QGuiApplication starts, so it's set here, after Qt. Numbers only: text, dates
        # and sorting keep the system's language.
        locale.setlocale(locale.LC_NUMERIC, "C")
        self.mpv = mpv_module.MPV(log_handler=self._log, loglevel="warn", **options)
        self.mpv.register_event_callback(self._on_event)

    # -- mpv's thread ------------------------------------------------------------------------

    @staticmethod
    def _log(level, prefix, text):
        log.log(logging.ERROR if level in ("fatal", "error") else logging.WARNING, "mpv %s: %s", prefix, text.strip())

    def _on_event(self, event):
        data = event.as_dict() if hasattr(event, "as_dict") else {}
        name = data.get("event")
        if name == b"start-file":
            self._started += 1
            self._entry = data.get("playlist_entry_id")
        elif name == b"end-file":
            reason = data.get("reason")
            # A new file replacing the old ends it too ("stop"): only a real end or failure counts,
            # and only for the newest file.
            if reason == b"error":
                log.warning("mpv couldn't play a file: %s", data.get("file_error"))
            if reason in (b"eof", b"error") and data.get("playlist_entry_id") == self._entry:
                self._events.append(("ended" if reason == b"eof" else "failed", self._started))

    def _current_file_started(self):
        """mpv is on the newest file handed to it, and that file is what was last asked for."""
        return self._opened_for == self._request and self._started == self._opened

    # -- the Qt thread -----------------------------------------------------------------------------

    def attach(self):
        """The drawing context is ready (attach_video): open what was asked for meanwhile."""
        self.ready = True
        if self._pending:
            path, start = self._pending
            self._pending = None
            self._open(path, start)

    def play(self, path, start=0.0):
        self.path, self.start, self.paused = path, float(start), False
        self._request += 1
        if not self.ready:
            self._pending = (path, start)
            return
        self._open(path, start)

    def _open(self, path, start):
        self._opened += 1
        self._opened_for = self._request
        self.mpv["start"] = "%.3f" % max(0.0, float(start))
        self.mpv.pause = False
        self.mpv.loadfile(self.locate(path) or path)

    def stop(self):
        self.path = None
        self._pending = None
        self._request += 1
        self.mpv.command("stop")

    def pause(self):
        if self.path is not None and not self.paused:
            self.paused = True
            self.mpv.pause = True

    def resume(self):
        if self.paused:
            self.paused = False
            self.mpv.pause = False

    def is_playing(self):
        return self.path is not None

    def is_paused(self):
        return self.paused

    def duration(self):
        """The file's length in seconds (mpv's), or 0 while it's still opening."""
        try:
            return float(self._property("duration") or 0)
        except (TypeError, ValueError):
            return 0.0

    def cache_level(self):
        """Kodi's Player.CacheLevel: how full the cache is, 0-100 (mpv's cache-buffering-state; 100 if unknown)."""
        try:
            level = self._property("cache-buffering-state")
            return int(level) if level is not None else 100
        except (TypeError, ValueError):
            return 100

    def seek_by(self, seconds):
        """Kodi's Seek(seconds) (the overlay's Left: "Seek backward"): from where it is, not before the start."""
        if self.path is None:
            return
        if not self._current_file_started():
            self.start = max(0.0, self.start + seconds)     # still opening: where it starts moves instead
            if self._pending:
                self._pending = (self._pending[0], self.start)
            return
        at = self.position() or 0.0
        try:
            self.mpv.command("seek", "%.3f" % max(0.0, at + seconds), "absolute")
        except Exception as error:                          # noqa: BLE001 - a seek that didn't take
            log.warning("seek: %s", error)

    def _property(self, name):
        try:
            return self.mpv._get_property(name)
        except Exception:
            return None

    def position(self):
        """Seconds into the file; while it's still opening, where it was asked to start."""
        if self.path is None:
            return None
        if self._current_file_started():
            at = self._property("time-pos")
            if at is not None:
                return float(at)
        return self.start

    def set_volume(self, volume):
        """Kodi's volume (a percentage over 60 dB, as Paragon TV's presets and Paragon Home set it), in mpv's terms
        (cubic): the same loudness as on the boxes' Kodi."""
        from .paragon_home import kodi_volume_to_mpv
        self.kodi_volume = max(0.0, min(100.0, float(volume)))
        self.mpv.volume = kodi_volume_to_mpv(self.kodi_volume)

    def media_info(self):
        """What Video Info shows: {"width", "height", "video_codec", "audio_codec", "audio_channels"} of the
        file playing (FFmpeg's codec names; DTS as Kodi 17 named it)."""
        from .videoinfo import kodi_audio_codec
        video = self._property("current-tracks/video") or {}
        audio = self._property("current-tracks/audio") or {}
        params = self._property("video-params") or {}
        return {"width": params.get("w") or video.get("demux-w"), "height": params.get("h") or video.get("demux-h"),
                "video_codec": video.get("codec") or "",
                "audio_codec": kodi_audio_codec(audio.get("codec") or "", audio.get("codec-profile") or ""),
                "audio_channels": audio.get("demux-channel-count") or (self._property("audio-params") or {}).get("channel-count")}

    def apply_settings(self, settings, passthrough):
        """Playback's settings (playback.py) for the file playing: Kodi's zoom as mpv's video-zoom, volume
        amplification in dB (volume-gain, up to 60), the audio offset (Kodi's "ahead by" is mpv's negative
        audio-delay), the audio stream (-1: mpv's own choice), subtitles shown or not, passthrough (S/PDIF /
        HDMI bitstream for the formats Kodi passed through)."""
        from .playback import mpv_zoom
        values = {"video-zoom": mpv_zoom(settings["zoom"]), "audio-delay": -float(settings["audio_delay"]),
                  "sub-visibility": "yes" if settings["subtitles"] else "no",
                  "aid": str(settings["audio_stream"] + 1) if settings["audio_stream"] >= 0 else "auto",
                  "audio-spdif": "ac3,eac3,dts,dts-hd,truehd" if passthrough else ""}
        for name, value in values.items():
            try:
                self.mpv[name] = value
            except Exception as error:                      # noqa: BLE001 - one setting mpv refuses
                log.warning("mpv: couldn't set %s: %s", name, error)
        gain = float(settings["amplification"])
        try:
            self.mpv["volume-gain-max"] = 60
            self.mpv["volume-gain"] = gain
        except Exception:                                   # noqa: BLE001 - an older mpv: a filter instead
            try:
                self.mpv["af"] = "lavfi=[volume=%gdB]" % gain if gain else ""
            except Exception as error:                      # noqa: BLE001
                log.warning("mpv: couldn't amplify: %s", error)

    def audio_streams(self):
        """[(language, title)] of the file's audio tracks, in order."""
        tracks = self._property("track-list") or []
        return [(t.get("lang") or "", t.get("title") or "") for t in tracks if t.get("type") == "audio"]

    def playing_passthrough(self):
        return str((self._property("audio-out-params") or {}).get("format", "")).startswith("spdif")

    def set_mute(self, muted):
        """The sidebar's Silence (Kodi's Mute): stays across files."""
        self.mpv.mute = bool(muted)

    def check_end(self):
        """Called often on the Qt thread: hand over mpv's reports about the file now playing."""
        while self._events:
            what, which = self._events.popleft()
            if which != self._opened or self._opened_for != self._request or self.path is None:
                continue                      # about a file that has been replaced or stopped since
            self.path = None
            callback = self.on_ended if what == "ended" else self.on_failed
            if callback:
                callback()
        if self.path is not None and self._codec_checked != self._opened and self._current_file_started():
            codec = self._property("current-tracks/video/codec")
            if codec:
                self._codec_checked = self._opened
                if str(codec).lower() in NEVER_DECODED:
                    # the owner's rule (2026-12-07): H.265 is never decoded on these boxes; the file counts as one
                    # that won't play, so the channel moves on to its next item
                    log.warning("skipping %s: it's %s, never decoded here", self.path, codec)
                    self.path = None
                    self.mpv.command("stop")
                    if self.on_failed:
                        self.on_failed()
                    return
        if not self.hwdec_reported and self.path is not None and self._current_file_started():
            codec = self._property("video-codec")
            if codec:
                self.hwdec_reported = True
                log.info("video: %s, hardware decoding: %s", codec, self._property("hwdec-current") or "no")

    def terminate(self):
        self.mpv.terminate()


def _software_gl():
    """The current OpenGL context is Mesa's software renderer (llvmpipe / softpipe)."""
    from PySide6.QtGui import QOpenGLContext
    context = QOpenGLContext.currentContext()
    if context is None:
        return False
    GL_RENDERER = 0x1F01
    try:
        renderer = context.functions().glGetString(GL_RENDERER) or ""
    except Exception:                           # noqa: BLE001 - not knowing = a real GPU's default
        return False
    renderer = renderer.decode() if isinstance(renderer, bytes) else str(renderer)
    return any(name in renderer.lower() for name in ("llvmpipe", "softpipe", "software rasterizer"))


def attach_video(window, player):
    """Have mpv draw the picture into `window` (a QQuickWindow) each frame, under everything else in it.

    As Qt's "OpenGL under QML" example: Qt clears the window, mpv's frame goes
    in (beforeRenderPassRecording), then Qt Quick draws the scene on top, so the
    scene's root must be see-through. mpv draws into a framebuffer of ours that
    is then copied into the window (ours, so Qt never frees it). Returns the
    object that does it; keep it.
    """
    from PySide6.QtCore import QObject, QRect, Qt, Signal
    from PySide6.QtGui import QOffscreenSurface, QOpenGLContext
    from PySide6.QtOpenGL import QOpenGLFramebufferObject
    from PySide6.QtQuick import QQuickOpenGLUtils

    def get_proc_address(_ctx, name):
        context = QOpenGLContext.currentContext()
        address = context.getProcAddress(name) if context else 0
        return int(address) if address else 0

    class Underlay(QObject):
        frame_ready = Signal()

        def __init__(self):
            super().__init__()
            self.context = None
            self.fbo = None         # mpv draws here (ours, not Qt's), then it's copied to the window
            self.fbo_drawn = False  # the framebuffer holds mpv's current picture
            self.rendered = False   # mpv drew this frame (told when it's on screen: report_swap)
            self.last_draw = 0.0    # seconds the video took in the last frame (the smoothness log's "video")
            self.free_asked = False
            self.surface = QOffscreenSurface()        # for freeing mpv's context once the window has gone
            self.surface.setFormat(window.format())
            self.surface.create()
            self._proc = player.mpv_module.MpvGlGetProcAddressFn(get_proc_address)
            self.frame_ready.connect(window.update, Qt.ConnectionType.QueuedConnection)
            window.beforeRenderPassRecording.connect(self._draw, Qt.ConnectionType.DirectConnection)
            window.frameSwapped.connect(self._swapped, Qt.ConnectionType.DirectConnection)

        def _swapped(self):
            if self.rendered and self.context is not None:
                self.rendered = False
                self.context.report_swap()      # mpv's frame timing: that picture is on the screen now

        def _draw(self):
            # Qt's drawing thread (the Qt thread, with QSG_RENDER_LOOP=basic), the window's GL context current.
            if self.free_asked:
                if self.context is not None:
                    self.context.free()
                    self.context = None
                    self.fbo = None
                return
            if self.context is None:
                if _software_gl():
                    # On Mesa's software OpenGL mpv's in-between pictures came out empty at some starts and
                    # stayed so: a black picture, or only the brightness (all green) (the boot test's virtual
                    # machine; reproduced on Xvfb, 1 start in 3). Its simple one-step drawing never did (22 of
                    # 22). Real GPUs keep mpv's default.
                    player.mpv["gpu-dumb-mode"] = "yes"
                    log.info("software OpenGL: mpv draws in one step")
                self.context = player.mpv_module.MpvRenderContext(
                    player.mpv, "opengl", opengl_init_params={"get_proc_address": self._proc}, **_native_display())
                self.context.update_cb = self.frame_ready.emit
                self.fbo_drawn = False
                player.attach()
            width = round(window.width() * window.effectiveDevicePixelRatio())
            height = round(window.height() * window.effectiveDevicePixelRatio())
            if self.fbo is None or self.fbo.width() != width or self.fbo.height() != height:
                self.fbo = QOpenGLFramebufferObject(width, height)
                self.fbo_drawn = False
            started = time.monotonic()
            window.beginExternalCommands()
            # Qt leaves its own GL state (stencil and depth tests, blending...) set from drawing the
            # scene; mpv expects GL's defaults.
            QQuickOpenGLUtils.resetOpenGLState()
            # libmpv: runs its pending work on this thread before each frame, and says whether there's a new picture.
            # Only then does mpv draw: a menu moving at 60 frames a second over a 24 a second show reuses the
            # picture in between instead of having mpv draw it again each time (the owner, 2026-12-12: the box
            # often managed only 30 frames a second while something moved).
            if self.context.update() or not self.fbo_drawn:
                self.context.render(flip_y=True, block_for_target_time=False,
                                    opengl_fbo={"w": width, "h": height, "fbo": self.fbo.handle()})
                self.fbo_drawn = True
                self.rendered = True
            QOpenGLFramebufferObject.blitFramebuffer(None, QRect(0, 0, width, height), self.fbo,
                                                     QRect(0, 0, width, height))
            QQuickOpenGLUtils.resetOpenGLState()
            window.endExternalCommands()
            self.last_draw = time.monotonic() - started

        def _free_now(self):
            """Free mpv's drawing context here and now, with the window's GL context made current."""
            import shiboken6
            from PySide6.QtQuick import QSGRendererInterface
            interface = window.rendererInterface()
            pointer = interface.getResource(window, QSGRendererInterface.Resource.OpenGLContextResource)
            address = int(pointer) if pointer is not None else 0     # a VoidPtr: "false" even when set
            if not address:
                return False
            gl = shiboken6.wrapInstance(address, QOpenGLContext)
            # The window is often hidden by now (Qt closes it on the way out): then a surface of our own.
            if not gl.makeCurrent(window) and not gl.makeCurrent(self.surface):
                return False
            self.context.free()
            self.context = None
            self.fbo = None
            return True

        def release(self, process_events):
            """Before mpv is closed: its drawing context goes first (mpv requires that). True once gone."""
            self.free_asked = True
            if self.context is None:
                return True
            try:
                if self._free_now():
                    return True
            except Exception as error:          # then at the next frame Qt draws
                log.warning("freeing mpv's picture directly failed: %s", error)
            for _ in range(50):
                if self.context is None:
                    return True
                window.update()
                process_events()
            return self.context is None

    return Underlay()
