#!/usr/bin/env python3
"""PR7-TV's video test: which engine plays the owner's channels better on a box.

Runs the two candidates, Qt Multimedia (what PR7-M uses) and mpv (libmpv),
one after the other on the same files from the server, full screen, and
writes a report to send back. For each engine:

- Tuning: each file opened partway in (40 %), as a channel does when you
  switch to it while a show is on, one after another: how long until the
  picture appears, and how close to the right moment it starts.
- Playing: 20 s of each: frames shown and dropped, CPU used, whether the
  graphics chip decodes (hardware decoding), the video and audio codecs.
- The next show: a file played to its end with the next one waiting: how
  long the screen is empty between them.
- Optionally (--soak MINUTES) a long run of random channel changes: errors,
  stalls (no new picture for 5 s) and memory growth.

Normally started by tools/video_test.sh, which installs what's needed and
mounts the shares. By hand:

    python3 video_test.py --media /mnt/pr7tv/TELEVISION /mnt/pr7tv/MOVIES

Needs PySide6 and python-mpv (with libmpv). Nothing is written anywhere but
the report.
"""

import argparse
import json
import os
import platform
import random
import re
import statistics
import subprocess
import sys
import tempfile
import threading
import time

VIDEO_EXTS = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".m2ts", ".webm", ".wmv", ".mpg", ".mpeg"}
START_FRACTION = 0.4
TIMEOUT = 30.0


# --- choosing the files ------------------------------------------------------

def find_files(folders, limit=20000):
    found = []
    for root in folders:
        for folder, dirs, files in os.walk(root):
            dirs.sort()
            for name in sorted(files):
                if os.path.splitext(name)[1].lower() in VIDEO_EXTS:
                    found.append(os.path.join(folder, name))
                    if len(found) >= limit:
                        return found
    return found


def kind_of(path):
    """The renamers' tags at the end of the name ("... - 1080 - 6 - EAC3 - None"), for variety."""
    parts = [p.strip() for p in os.path.splitext(os.path.basename(path))[0].split(" - ")]
    tail = parts[-4:] if len(parts) >= 5 else []
    return " ".join(tail[:3]).upper() or os.path.splitext(path)[1].lower()


def pick(files, count, seed):
    """`count` files, spread over the different kinds (resolution, channels, audio codec)."""
    rng = random.Random(seed)
    groups = {}
    for path in files:
        groups.setdefault(kind_of(path), []).append(path)
    for paths in groups.values():
        rng.shuffle(paths)
    order = sorted(groups, key=lambda k: (-len(groups[k]), k))
    chosen = []
    while len(chosen) < count and any(groups[k] for k in order):
        for k in order:
            if groups[k] and len(chosen) < count:
                chosen.append(groups[k].pop())
    return chosen


# --- measuring ---------------------------------------------------------------

def cpu_seconds():
    t = os.times()
    return t.user + t.system


def rss_mb():
    try:
        with open("/proc/self/status") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except OSError:
        pass
    return 0.0


# --- Qt Multimedia -------------------------------------------------------------

def run_qt(files, seconds, soak, offscreen):
    if offscreen:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QLoggingCategory, QUrl, qInstallMessageHandler, qVersion
    from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget
    from PySide6.QtWidgets import QApplication

    qt_log = []

    def on_message(mode, context, message):
        category = context.category or ""
        if len(qt_log) < 600 and not category.endswith(("codecstorage", "metadata")):
            qt_log.append("%s: %s" % (category, message))

    QLoggingCategory.setFilterRules("qt.multimedia.ffmpeg*=true\nqt.multimedia.ffmpeg.*.debug=true")
    qInstallMessageHandler(on_message)

    app = QApplication.instance() or QApplication(sys.argv)
    widget = QVideoWidget()
    widget.setStyleSheet("background: black")
    widget.showFullScreen()
    player = QMediaPlayer()
    audio = QAudioOutput()
    audio.setVolume(0.3)
    player.setAudioOutput(audio)
    player.setVideoOutput(widget)
    sink = widget.videoSink()

    state = {"frames": 0, "first": None, "last": None, "error": ""}

    def on_frame(frame):
        now = time.monotonic()
        if not frame.isValid():
            return
        state["frames"] += 1
        state["last"] = now
        if state["first"] is None:
            start = frame.startTime()
            state["first"] = (now, start / 1e6 if start >= 0 else None)

    def on_error(error, text):
        state["error"] = "%s %s" % (error, text)

    sink.videoFrameChanged.connect(on_frame)
    player.errorOccurred.connect(on_error)

    def wait(cond, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            app.processEvents(QEventLoop.AllEvents, 20)
            if cond():
                return True
            time.sleep(0.003)
        return cond()

    Status = QMediaPlayer.MediaStatus

    def metadata():
        md = player.metaData()
        out = {}
        for name, key in (("video codec", QMediaMetaData.Key.VideoCodec), ("audio codec", QMediaMetaData.Key.AudioCodec),
                          ("resolution", QMediaMetaData.Key.Resolution), ("frame rate", QMediaMetaData.Key.VideoFrameRate)):
            try:
                out[name] = md.stringValue(key)
            except Exception:
                pass
        out["audio tracks"] = len(player.audioTracks())
        return out

    def tune(path, fraction=START_FRACTION, from_end=None):
        """Open path partway in, as a channel change. Result dict."""
        result = {"file": path}
        state.update(first=None, error="", frames=0)
        started = time.monotonic()
        player.setSource(QUrl.fromLocalFile(path))
        if not wait(lambda: player.mediaStatus() in (Status.LoadedMedia, Status.BufferedMedia, Status.InvalidMedia)
                    or state["error"], TIMEOUT):
            result["error"] = "did not load in %d s" % TIMEOUT
            return result
        if player.mediaStatus() == Status.InvalidMedia or state["error"]:
            result["error"] = state["error"] or "invalid media"
            return result
        duration = player.duration() / 1000.0
        target = duration - from_end if from_end else duration * fraction
        result["duration"] = round(duration, 1)
        result["target"] = round(target, 2)
        player.setPosition(int(target * 1000))
        player.play()
        if not wait(lambda: state["first"] is not None or state["error"], TIMEOUT) or state["first"] is None:
            result["error"] = state["error"] or "no picture in %d s" % TIMEOUT
            return result
        seen, pts = state["first"]
        result["picture after"] = round(seen - started, 3)
        if pts is not None:
            result["started at"] = round(pts, 2)
            result["start error"] = round(pts - target, 2)
        if pts is None or abs(pts - target) > 2:
            # The seek before play didn't take: what a seek once playing costs.
            state["first"] = None
            again = time.monotonic()
            player.setPosition(int(target * 1000))
            if wait(lambda: state["first"] is not None and state["first"][1] is not None
                    and abs(state["first"][1] - target) < 2, TIMEOUT):
                result["re-seek picture after"] = round(state["first"][0] - again, 3)
                result["start error after re-seek"] = round(state["first"][1] - target, 2)
            else:
                result["re-seek"] = "never reached the right moment"
        result.update(metadata())
        return result

    def play_for(result, secs):
        frames0, cpu0, t0 = state["frames"], cpu_seconds(), time.monotonic()
        stall = [0.0]

        def watch():
            if state["last"] is not None and time.monotonic() - state["last"] > stall[0]:
                stall[0] = time.monotonic() - state["last"]
            return False

        wait(watch, secs)
        elapsed = time.monotonic() - t0
        result["frames per second shown"] = round((state["frames"] - frames0) / elapsed, 2)
        result["cpu %"] = round(100.0 * (cpu_seconds() - cpu0) / elapsed, 1)
        result["longest gap between pictures"] = round(stall[0], 3)
        if state["error"]:
            result["error"] = state["error"]

    results = {"engine": "Qt Multimedia", "version": "Qt %s, PySide6 %s" % (qVersion(), _pyside_version()),
               "tuning": [], "next show": None, "soak": None}
    for path in files:
        r = tune(path)
        if "error" not in r:
            play_for(r, seconds)
        results["tuning"].append(r)
        log("qt", r)

    playable = [r["file"] for r in results["tuning"] if "error" not in r]
    if len(playable) >= 2:
        results["next show"] = qt_next_show(player, state, wait, Status, QUrl, playable[0], playable[1], tune)
        log("qt next show", results["next show"])

    if soak:
        results["soak"] = run_soak(files, soak, lambda p: tune(p, random.uniform(0.05, 0.9)),
                                   lambda: state["last"], wait,
                                   lambda: player.mediaStatus() == Status.EndOfMedia)
    player.stop()
    results["hardware decoding (Qt's log)"] = [line for line in qt_log
                                               if re.search(r"hw|hardware|vaapi|vdpau|device|decoder", line, re.I)][:40]
    results["qt log, first lines"] = qt_log[:40]
    widget.close()
    return results


def qt_next_show(player, state, wait, Status, QUrl, first, second, tune):
    """Play `first` to its end, then `second` at once, as a channel does: the empty gap between."""
    r = tune(first, from_end=6)
    if "error" in r:
        return {"error": r["error"]}
    if not wait(lambda: player.mediaStatus() == Status.EndOfMedia or state["error"], 30):
        return {"error": "never reached the end"}
    last_picture = state["last"]
    state.update(first=None)
    player.setSource(QUrl.fromLocalFile(second))
    player.play()
    if not wait(lambda: state["first"] is not None or state["error"], TIMEOUT):
        return {"error": state["error"] or "next show never started"}
    return {"empty screen between shows (s)": round(state["first"][0] - last_picture, 3)}


def _pyside_version():
    try:
        import PySide6
        return PySide6.__version__
    except Exception:
        return "?"


# --- mpv ------------------------------------------------------------------------

def run_mpv(files, seconds, soak, offscreen):
    import mpv

    mpv_log = []

    def on_log(level, prefix, text):
        if len(mpv_log) < 400 and level in ("fatal", "error", "warn", "info"):
            mpv_log.append("%s %s: %s" % (level, prefix, text.strip()))

    options = dict(hwdec="auto-safe", hr_seek="yes", keep_open="no", fullscreen=True, osc=False,
                   input_default_bindings=False, volume=30, idle="yes", force_window="yes", log_handler=on_log,
                   loglevel="info")
    if offscreen:
        options.update(vo="null", ao="null", force_window="no")
    player = mpv.MPV(**options)
    events = {"restart": threading.Event(), "end": threading.Event(), "error": ""}
    times = {"restart": None, "end": None}

    def on_event(event):
        data = event.as_dict() if hasattr(event, "as_dict") else {}
        name = data.get("event")
        if name == b"playback-restart":
            times["restart"] = time.monotonic()
            events["restart"].set()
        elif name == b"end-file":
            # Opening another file ends the current one too ("stop"); only a real end counts.
            reason = data.get("reason")
            if reason == b"error":
                events["error"] = "mpv could not play the file (%s)" % data.get("file_error")
                events["restart"].set()
            if reason in (b"eof", b"error"):
                times["end"] = time.monotonic()
                events["end"].set()

    player.register_event_callback(on_event)
    times["moved"] = None

    def on_position(name, value):
        times["moved"] = time.monotonic()

    player.observe_property("time-pos", on_position)

    def prop(name):
        """A property (player["x"] would be an option)."""
        try:
            return player._get_property(name)
        except Exception:
            return None

    def tune(path, fraction=START_FRACTION, from_end=None):
        result = {"file": path}
        events["restart"].clear()
        events["error"] = ""
        started = time.monotonic()
        player["start"] = ("-%d" % from_end) if from_end else ("%d%%" % round(fraction * 100))
        player.loadfile(path)
        if not events["restart"].wait(TIMEOUT) or events["error"]:
            result["error"] = events["error"] or "no picture in %d s" % TIMEOUT
            return result
        result["picture after"] = round(times["restart"] - started, 3)
        duration = prop("duration") or 0
        if not duration or not prop("video-codec"):
            result["error"] = "no picture: mpv found no video in the file"
            return result
        target = duration - from_end if from_end else duration * fraction
        pos = prop("time-pos")
        result["duration"] = round(duration, 1)
        result["target"] = round(target, 2)
        if pos is not None:
            result["started at"] = round(pos, 2)
            result["start error"] = round(pos - target, 2)
        result["video codec"] = prop("video-codec")
        result["audio codec"] = prop("audio-codec-name")
        result["resolution"] = "%sx%s" % (prop("width"), prop("height"))
        result["frame rate"] = prop("container-fps")
        result["audio channels"] = prop("audio-params/channel-count")
        result["hardware decoding"] = prop("hwdec-current") or "no"
        return result

    def play_for(result, secs):
        drops0 = (prop("frame-drop-count") or 0) + (prop("decoder-frame-drop-count") or 0)
        delayed0 = prop("vo-delayed-frame-count") or 0
        pos0, cpu0, t0 = prop("time-pos") or 0, cpu_seconds(), time.monotonic()
        longest = 0.0
        last_pos, last_move = pos0, t0
        while time.monotonic() - t0 < secs:
            time.sleep(0.05)
            pos = prop("time-pos")
            if pos is not None and pos != last_pos:
                longest = max(longest, time.monotonic() - last_move)
                last_pos, last_move = pos, time.monotonic()
        elapsed = time.monotonic() - t0
        fps = prop("container-fps") or 0
        played = (prop("time-pos") or pos0) - pos0
        drops = (prop("frame-drop-count") or 0) + (prop("decoder-frame-drop-count") or 0) - drops0
        result["frames per second shown"] = round(played * fps / elapsed - drops / elapsed, 2) if fps else None
        result["dropped frames"] = drops
        result["late frames"] = (prop("vo-delayed-frame-count") or 0) - delayed0
        result["cpu %"] = round(100.0 * (cpu_seconds() - cpu0) / elapsed, 1)
        result["longest gap between pictures"] = round(longest, 3)
        result["audio/video drift (s)"] = prop("avsync")

    results = {"engine": "mpv", "version": "%s, python-mpv %s" % (player.mpv_version, _mpv_module_version()),
               "tuning": [], "next show": None, "soak": None}
    for path in files:
        r = tune(path)
        if "error" not in r:
            play_for(r, seconds)
        results["tuning"].append(r)
        log("mpv", r)

    playable = [r["file"] for r in results["tuning"] if "error" not in r]
    if len(playable) >= 2:
        r = tune(playable[0], from_end=6)
        if "error" in r:
            results["next show"] = {"error": r["error"]}
        else:
            events["end"].clear()
            events["restart"].clear()
            player.playlist_append(playable[1])
            player["start"] = "0"
            if events["end"].wait(30) and events["restart"].wait(TIMEOUT):
                results["next show"] = {"empty screen between shows (s)": round(times["restart"] - times["end"], 3)}
            else:
                results["next show"] = {"error": "the next show never started"}
        log("mpv next show", results["next show"])

    if soak:
        def soak_tune(path):
            events["end"].clear()
            return tune(path, random.uniform(0.05, 0.9))

        results["soak"] = run_soak(files, soak, soak_tune, lambda: times["moved"],
                                   lambda cond, t: (time.sleep(t), cond())[1], events["end"].is_set)
    results["mpv log"] = [line for line in mpv_log if not line.startswith("info")][:60]
    results["hardware decoding (mpv's log)"] = [line for line in mpv_log if re.search(r"hwdec|vaapi|Using hardware", line)][:20]
    player.terminate()
    return results


def _mpv_module_version():
    try:
        from importlib.metadata import version
        return version("mpv")
    except Exception:
        return "?"


# --- the long run ------------------------------------------------------------------

def run_soak(files, minutes, tune, last_picture, wait, ended):
    """Random channel changes every 30-120 s for `minutes`; errors, stalls and memory.

    A show that reaches its end moves on to the next change (not a stall).
    """
    rng = random.Random(7)
    end = time.monotonic() + minutes * 60
    changes = errors = stalls = 0
    rss_start = rss_mb()
    while time.monotonic() < end:
        r = tune(rng.choice(files))
        changes += 1
        if "error" in r:
            errors += 1
        hold = min(rng.uniform(30, 120), max(0, end - time.monotonic()))
        hold_end = time.monotonic() + hold
        while time.monotonic() < hold_end and not ended():
            wait(lambda: False, 1.0)
            last = last_picture()
            if ended():
                break
            if last is not None and time.monotonic() - last > 5:
                stalls += 1
                break
    return {"minutes": minutes, "channel changes": changes, "failed": errors, "stalls over 5 s": stalls,
            "memory at start (MB)": round(rss_start, 1), "memory at end (MB)": round(rss_mb(), 1)}


# --- the report ------------------------------------------------------------------------

def log(tag, result):
    print("[%s] %s" % (tag, json.dumps(result, default=str)), flush=True)


def system_info():
    def run(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception:
            return ""

    info = {"python": platform.python_version(), "kernel": platform.release()}
    try:
        with open("/etc/os-release") as handle:
            info["system"] = dict(line.strip().split("=", 1) for line in handle if "=" in line).get(
                "PRETTY_NAME", "").strip('"')
    except OSError:
        pass
    cpu = re.search(r"model name\s*:\s*(.*)", open("/proc/cpuinfo").read()) if os.path.exists("/proc/cpuinfo") else None
    info["cpu"] = "%s (%d threads)" % (cpu.group(1) if cpu else "?", os.cpu_count() or 0)
    mem = re.search(r"MemTotal:\s*(\d+)", open("/proc/meminfo").read()) if os.path.exists("/proc/meminfo") else None
    info["memory (GB)"] = round(int(mem.group(1)) / 1048576, 1) if mem else None
    info["graphics"] = [line for line in run(["lspci", "-nn"]).splitlines() if re.search(r"VGA|3D|Display", line)]
    vainfo = run(["vainfo"]) + "\n" + run(["vainfo", "--display", "drm"])
    info["vaapi driver"] = sorted(set(re.findall(r"Driver version: (.*)", vainfo)))
    info["vaapi decoders"] = sorted(set(re.findall(r"(VAProfile\w+)\s*:\s*VAEntrypointVLD", vainfo)))
    info["session"] = os.environ.get("XDG_SESSION_TYPE", "?")
    return info


def summary(results):
    lines = []
    for engine in results:
        if "fatal" in engine:
            lines.append("%s: could not run (%s)" % (engine.get("engine"), engine["fatal"]))
            continue
        ok = [r for r in engine["tuning"] if "error" not in r]
        bad = len(engine["tuning"]) - len(ok)
        pick_ = lambda key: [r[key] for r in ok if isinstance(r.get(key), (int, float))]  # noqa: E731
        tune_times = [r.get("re-seek picture after", r["picture after"]) for r in ok]
        errors = [abs(r.get("start error after re-seek", r.get("start error", 0)) or 0) for r in ok]
        cpu = pick_("cpu %")
        gaps = pick_("longest gap between pictures")
        hw = sorted({str(r.get("hardware decoding")) for r in ok if r.get("hardware decoding")})
        qt_hw = engine.get("hardware decoding (Qt's log)")
        if qt_hw is not None:
            misses = sum(1 for line in qt_hw if "No HW decoder found" in line)
            context = [line.split(": ", 1)[1].strip() for line in qt_hw if "HW context" in line or "hw context" in line]
            hw = ["no HW decoder found for %d video streams" % misses if misses else "Qt didn't say it lacked one"]
            hw += context[:3]
        lines.append("%s (%s)" % (engine["engine"], engine["version"]))
        if tune_times:
            lines.append("  channel change, picture after: median %.2f s, worst %.2f s"
                         % (statistics.median(tune_times), max(tune_times)))
            lines.append("  starts at the right moment within: median %.2f s, worst %.2f s"
                         % (statistics.median(errors), max(errors)))
            reseeks = sum(1 for r in ok if "re-seek picture after" in r or "re-seek" in r)
            if reseeks:
                lines.append("  needed a second seek once playing: %d of %d files" % (reseeks, len(ok)))
        if cpu:
            lines.append("  CPU while playing: median %.0f %%, worst %.0f %%" % (statistics.median(cpu), max(cpu)))
        if gaps:
            lines.append("  longest freeze while playing: %.2f s" % max(gaps))
        if hw:
            lines.append("  hardware decoding: %s" % ", ".join(hw))
        drops = pick_("dropped frames")
        if drops:
            lines.append("  dropped frames: %d in all" % sum(drops))
        lines.append("  files that failed: %d of %d" % (bad, len(engine["tuning"])))
        if engine.get("next show"):
            lines.append("  next show: %s" % json.dumps(engine["next show"]))
        if engine.get("soak"):
            lines.append("  long run: %s" % json.dumps(engine["soak"]))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--media", nargs="+", help="folders to take files from (the mounted shares)")
    parser.add_argument("--files", type=int, default=8, help="how many files (default 8)")
    parser.add_argument("--seconds", type=int, default=20, help="seconds to play each (default 20)")
    parser.add_argument("--soak", type=float, default=0, help="minutes of random channel changes per engine")
    parser.add_argument("--engine", choices=("qt", "mpv", "both"), default="both")
    parser.add_argument("--offscreen", action="store_true", help="no window or sound (for testing the test)")
    parser.add_argument("--out", default=os.path.expanduser("~/pr7tv-video-test.txt"))
    parser.add_argument("--list", help=argparse.SUPPRESS)
    parser.add_argument("--json", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.list:  # one engine, in its own process
        with open(args.list) as handle:
            files = json.load(handle)
        runner = run_qt if args.engine == "qt" else run_mpv
        try:
            result = runner(files, args.seconds, args.soak, args.offscreen)
        except Exception as error:
            import traceback
            result = {"engine": args.engine, "fatal": "%s: %s" % (type(error).__name__, error),
                      "traceback": traceback.format_exc()}
        with open(args.json, "w") as handle:
            json.dump(result, handle, indent=1, default=str)
        return 0

    if not args.media:
        parser.error("--media is needed")
    print("Looking for video in %s ..." % ", ".join(args.media), flush=True)
    found = find_files(args.media)
    if not found:
        print("No video files found there.", file=sys.stderr)
        return 1
    files = pick(found, args.files, seed=len(found))
    print("Testing with %d of %d files:\n  %s" % (len(files), len(found), "\n  ".join(files)), flush=True)

    work = tempfile.mkdtemp(prefix="pr7tv-video-test-")
    listing = os.path.join(work, "files.json")
    with open(listing, "w") as handle:
        json.dump(files, handle)

    results = []
    for engine in (("qt", "mpv") if args.engine == "both" else (args.engine,)):
        print("\n=== %s ===" % engine, flush=True)
        out = os.path.join(work, engine + ".json")
        cmd = [sys.executable, os.path.abspath(__file__), "--engine", engine, "--list", listing, "--json", out,
               "--seconds", str(args.seconds), "--soak", str(args.soak)] + (["--offscreen"] if args.offscreen else [])
        # The engines' own chatter (FFmpeg's stream listings, ...) goes to a file, not the screen.
        with open(os.path.join(work, engine + ".log"), "w") as chatter:
            code = subprocess.run(cmd, stderr=chatter).returncode
        try:
            with open(out) as handle:
                results.append(json.load(handle))
        except (OSError, ValueError):
            with open(os.path.join(work, engine + ".log"), errors="replace") as chatter:
                tail = chatter.read()[-3000:]
            results.append({"engine": engine, "fatal": "crashed (exit %s, no result written)" % code,
                            "last output": tail})

    report = ["PR7-TV video test, %s" % time.strftime("%Y-%m-%d %H:%M"), "",
              "SUMMARY", summary(results), "", "THIS BOX", json.dumps(system_info(), indent=1), "",
              "FILES", "\n".join(files), "", "DETAILS", json.dumps(results, indent=1, default=str)]
    with open(args.out, "w") as handle:
        handle.write("\n".join(report) + "\n")
    print("\n" + "\n".join(report[:4]))
    print("\nThe full report is in %s - please send that file." % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
