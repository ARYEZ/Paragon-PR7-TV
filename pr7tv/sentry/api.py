"""The part of Kodi's web API Paragon Sentry asks of the box it watches, served by every PR7-TV box (port 8080).

Paragon Sentry (script.paragonsentry) shows what another box is playing. It asked that box's Kodi over HTTP:
POST /jsonrpc (JSON-RPC 2.0) and GET / HEAD /image/<image://...> for pictures. PR7-TV runs no Kodi, so this
answers those questions the way Kodi did, from what PR7-TV knows (the owner, 2026-12-12: Sentry runs on a PR7-TV
box, watching another):

    JSONRPC.Ping                     "pong"
    Player.GetActivePlayers          [] or [{"playerid": 1, "type": "video"}] ({0, "audio"} for a song)
    Player.GetProperties             speed, time, totaltime, percentage, position, ...
    Player.GetItem                   {"item": {"file": <the recorded file, nfs://...>, "title", "label", "type"}}
    XBMC.GetInfoLabels               System.CPUUsage ("CPU0: 12% CPU1: 8%"), System.CPUTemperature ("45°C"),
                                     System.CpuFrequency ("1800.00 MHz"), System.Memory(used/free/total) ("1234MB"),
                                     Network.IPAddress, System.FriendlyName, System.BuildVersion, Player.CacheLevel, ...
    VideoLibrary.GetRecentlyAddedEpisodes   the newest episodes (Channel 99's dates added: the file's time)
    VideoLibrary.GetTVShows / GetEpisodes / GetMovies, AudioLibrary.GetAlbums / GetArtists   their totals
    Application.GetProperties        version (17.6, the Kodi PR7-TV answers as; revision: PR7-TV's), name, volume, muted
    System.Reboot                    "OK", then the box reboots (the app's callback: systemctl reboot)
    GUI.ShowNotification             "OK", the notice on this box's screen (the app's callback)
    anything else                    Kodi's "Method not found." error

Paragon Transit on another box asks some of these too (its Box status, Reboot, the "Skin reloaded" notice, the alerts'
ping): JSONRPC.Ping, Application.GetProperties (version), Player.GetActivePlayers / GetItem (title, showtitle, season,
episode, artist), XBMC.GetInfoLabels (System.FreeSpace, System.Uptime, System.Memory(free), System.CPUTemperature),
System.Reboot and GUI.ShowNotification. Its "Reload the skin" goes to Kodi's EventServer (UDP 9777): serve_events.

/image/ takes Kodi's image://<url-quoted path>/ (Sentry wraps it once more, and sometimes twice) and serves the file:
a recorded path (nfs://...) through the box's mounts, or a local path, only from the box's media mounts and its
Paragon TV folder. HEAD says whether it's there.

No Qt here: playing() is a snapshot the app keeps up to date (set_playing), read on the server's threads.
"""

import datetime as _dt
import json
import logging
import mimetypes
import os
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger("pr7tv.sentry")

PORT = 8080
PICTURES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif",
            ".webp": "image/webp", ".tbn": "image/jpeg"}


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def cpu_usage(sample=0.25, read=_read, sleep=time.sleep):
    """Kodi's System.CPUUsage: each core's use over `sample` seconds, "CPU0: 12% CPU1: 8%"."""
    def times():
        cores = {}
        for line in read("/proc/stat").splitlines():
            parts = line.split()
            if parts and parts[0].startswith("cpu") and parts[0] != "cpu":
                values = [int(v) for v in parts[1:]]
                cores[int(parts[0][3:])] = (sum(values), values[3] + (values[4] if len(values) > 4 else 0))
        return cores
    before = times()
    sleep(sample)
    after = times()
    shown = []
    for core in sorted(after):
        total = after[core][0] - before.get(core, (0, 0))[0]
        idle = after[core][1] - before.get(core, (0, 0))[1]
        shown.append("CPU%d: %d%%" % (core, round(100.0 * (total - idle) / total) if total > 0 else 0))
    return " ".join(shown)


def cpu_frequency(read=_read):
    """Kodi's System.CpuFrequency: "1800.00 MHz" (the cores' average)."""
    speeds = []
    for line in read("/proc/cpuinfo").splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "cpu MHz":
            try:
                speeds.append(float(value))
            except ValueError:
                pass
    return "%.2f MHz" % (sum(speeds) / len(speeds)) if speeds else ""


def memory(read=_read):
    """(used, free, total) as Kodi's System.Memory(...): "1234MB"."""
    values = {}
    for line in read("/proc/meminfo").splitlines():
        key, _, value = line.partition(":")
        values[key] = int(value.split()[0]) if value.split() else 0
    total = values.get("MemTotal", 0) // 1024
    free = values.get("MemAvailable", values.get("MemFree", 0)) // 1024
    return "%dMB" % (total - free), "%dMB" % free, "%dMB" % total


def temperature():
    """Kodi's System.CPUTemperature: "45°C" (the package's sensor), or ""."""
    from ..channel99.boxstats import cpu_temperature
    found = cpu_temperature()
    return "%s°C" % found if found else ""


def uptime(read=_read):
    """Kodi's System.Uptime, from the box's uptime: "2 Days, 3 Hours, 5 Minutes", "3 Hours, 5 Minutes" or
    "5 Minutes" (CSysInfoJob::GetSystemUpTime, strings 12393 / 12392 / 12391). Kodi counted from its own start, which
    on the boxes was the box's."""
    try:
        minutes = int(float(read("/proc/uptime").split()[0]) // 60)
    except (ValueError, IndexError):
        return ""
    days, hours, minutes = minutes // 1440, minutes // 60 % 24, minutes % 60
    if days:
        return "%d Days, %d Hours, %d Minutes" % (days, hours, minutes)
    if hours:
        return "%d Hours, %d Minutes" % (hours, minutes)
    return "%d Minutes" % minutes


def unwrap_image(path):
    """Kodi's /image/ path -> the file it names: url-unquoted, image://...(/) taken off, as often as it's wrapped."""
    path = urllib.parse.unquote(path)
    for _ in range(5):
        if not path.startswith("image://"):
            break
        path = urllib.parse.unquote(path[len("image://"):])
        if path.endswith("/"):
            path = path[:-1]
    return path


def kodi_time(seconds):
    seconds = max(0, int(seconds or 0))
    return {"hours": seconds // 3600, "minutes": seconds // 60 % 60, "seconds": seconds % 60, "milliseconds": 0}


class KodiApi:
    """The answers. playing() -> None or {"type": "video"|"audio", "file", "title", "position", "duration",
    "paused", "cache"}; library_items() -> the library's items; local_path(recorded) -> the file here (or None);
    added() -> {recorded file: "YYYY-MM-DD HH:MM:SS"}; roots: the folders /image/ may serve from."""

    def __init__(self, library_items=lambda: [], local_path=lambda path: None, added=lambda: {}, roots=(),
                 version="", name=None, cpu=cpu_usage, reboot=None, notify=None, volume=lambda: (100, False)):
        """reboot(): restart the box (None: refused, as on a computer trying PR7-TV out); notify(heading, message,
        image, seconds): a notice on this box's screen; volume() -> (Kodi's percentage, muted)."""
        self._playing = None
        self._lock = threading.Lock()
        self.library_items = library_items
        self.local_path = local_path
        self.added = added
        self.roots = [os.path.realpath(root) for root in roots if root]
        self.version = version
        self.name = name or socket.gethostname()
        self.cpu = cpu
        self.reboot = reboot
        self.notify = notify
        self.volume = volume

    # -- what's playing (kept by the app, on its own thread) --------------------------------------
    def set_playing(self, playing):
        with self._lock:
            self._playing = dict(playing) if playing else None

    def playing(self):
        with self._lock:
            return dict(self._playing) if self._playing else None

    # -- JSON-RPC -------------------------------------------------------------------------------
    def call(self, method, params):
        """(result, error): one of them None."""
        handler = getattr(self, "_" + method.replace(".", "_"), None)
        if handler is None:
            return None, {"code": -32601, "message": "Method not found."}
        try:
            return handler(params if isinstance(params, dict) else {}), None
        except Exception as error:                      # noqa: BLE001 - Kodi answers a bad call with an error
            log.warning("sentry api: %s: %s", method, error)
            return None, {"code": -32602, "message": "Invalid params."}

    def _JSONRPC_Ping(self, params):
        return "pong"

    def _Application_GetProperties(self, params):
        volume, muted = self.volume()
        revision = self.version or "PR7-TV"
        known = {"version": {"major": 17, "minor": 6, "revision": revision, "tag": "stable"}, "name": "Kodi",
                 "volume": int(round(volume)), "muted": bool(muted)}
        return {name: known[name] for name in params.get("properties") or () if name in known}

    def _System_Reboot(self, params):
        """Kodi answers, then goes down: the reboot a second later, so the answer gets out first."""
        if self.reboot is None:
            raise ValueError("this isn't a PR7-TV box")
        threading.Timer(1.0, self.reboot).start()
        return "OK"

    def _GUI_ShowNotification(self, params):
        if not params.get("title") or not params.get("message"):
            raise ValueError("title and message are needed")
        if self.notify is not None:
            seconds = float(params.get("displaytime") or 5000) / 1000.0
            self.notify(str(params["title"]), str(params["message"]), str(params.get("image") or ""), seconds)
        return "OK"

    def _Player_GetActivePlayers(self, params):
        playing = self.playing()
        if not playing:
            return []
        audio = playing.get("type") == "audio"
        return [{"playerid": 0 if audio else 1, "playertype": "internal", "type": "audio" if audio else "video"}]

    def _Player_GetProperties(self, params):
        playing = self.playing() or {}
        position, duration = playing.get("position") or 0, playing.get("duration") or 0
        known = {"speed": 0 if playing.get("paused") or not playing else 1, "time": kodi_time(position),
                 "totaltime": kodi_time(duration), "position": 0,
                 "percentage": round(100.0 * position / duration, 2) if duration else 0.0,
                 "currentaudiostream": {}, "subtitleenabled": False, "playlistid": 1, "type": playing.get("type", "")}
        return {name: known.get(name) for name in params.get("properties") or known}

    def _Player_GetItem(self, params):
        playing = self.playing()
        if not playing:
            return {"item": {"type": "unknown", "label": "", "title": "", "file": ""}}
        title = playing.get("title") or os.path.splitext(os.path.basename(playing.get("file", "")))[0]
        kind = "song" if playing.get("type") == "audio" else playing.get("kind") or "unknown"
        item = {"type": kind, "label": title, "title": title, "file": playing.get("file", ""),
                "streamdetails": {"audio": [], "video": [], "subtitle": []}}
        # the library's fields, when asked for (Kodi gives what's asked: "" / -1 / [] for what an item hasn't got)
        wanted = params.get("properties") or ()
        extra = {"showtitle": playing.get("showtitle") or "", "season": playing.get("season", -1),
                 "episode": playing.get("episode", -1),
                 "artist": [playing["artist"]] if playing.get("artist") else []}
        item.update({name: value for name, value in extra.items() if name in wanted})
        return {"item": item}

    def _XBMC_GetInfoLabels(self, params):
        labels = params.get("labels") or []
        used, free, total = memory()
        playing = self.playing() or {}
        now = _dt.datetime.now()
        try:
            # Kodi 17 on Linux: "/" (CSysInfo::GetDiskSpace), "%i MB Free" / "%i MB Total" (strings 160, 20161)
            disk = os.statvfs("/")
            free_space = "%d MB Free" % (disk.f_bavail * disk.f_frsize // (1024 * 1024))
            total_space = "%d MB Total" % (disk.f_blocks * disk.f_frsize // (1024 * 1024))
        except OSError:
            free_space = total_space = ""
        position, duration = playing.get("position") or 0, playing.get("duration") or 0
        known = {
            "System.CPUTemperature": temperature,
            "System.CpuFrequency": cpu_frequency,
            "System.Memory(used)": lambda: used, "System.Memory(free)": lambda: free,
            "System.Memory(total)": lambda: total,
            "Network.IPAddress": self._ip, "System.FriendlyName": lambda: self.name,
            "System.BuildVersion": lambda: self.version,
            "System.Date": lambda: now.strftime("%A, %B %d, %Y"), "System.Time": lambda: now.strftime("%I:%M %p"),
            "System.FreeSpace": lambda: free_space, "System.TotalSpace": lambda: total_space,
            "System.Uptime": uptime, "System.TotalUptime": uptime,
            "System.ScreenResolution": lambda: "1920x1080 @ 60.00Hz - Full Screen",
            "Player.CacheLevel": lambda: str(int(playing.get("cache", 100) or 0)) if playing else "",
            "Player.Progress": lambda: str(int(100 * position / duration)) if duration else "",
        }
        answer = {}
        usage = None
        for label in labels:
            if label == "System.CPUUsage" or label.startswith("System.CoreUsage("):
                if usage is None:
                    usage = self.cpu()
                if label == "System.CPUUsage":
                    answer[label] = usage
                else:
                    core = label[len("System.CoreUsage("):-1]
                    found = [part for part in usage.split("CPU")[1:] if part.split(":")[0] == core]
                    answer[label] = found[0].split(":")[1].strip().rstrip("%").strip() if found else ""
            else:
                value = known.get(label)
                answer[label] = value() if value else ""
        return answer

    @staticmethod
    def _ip():
        from ..channel99.boxstats import ip_address
        return ip_address()

    def _episodes(self):
        from ..engine.library import EPISODES
        return [item for item in self.library_items() if item.kind == EPISODES]

    def _VideoLibrary_GetRecentlyAddedEpisodes(self, params):
        from ..channel99.recent import poster_in, show_folder
        dates = self.added()
        episodes = [item for item in self._episodes() if item.file in dates]
        episodes.sort(key=lambda item: dates[item.file], reverse=True)
        limits = params.get("limits") or {}
        start, end = int(limits.get("start", 0) or 0), limits.get("end")
        chosen = episodes[start:int(end)] if end is not None else episodes[start:]
        found = []
        for number, item in enumerate(chosen, start=start + 1):
            local = self.local_path(item.file) or ""
            poster = poster_in(show_folder(local)) if local else ""
            art = {"tvshow.poster": "image://%s/" % urllib.parse.quote(poster, safe="")} if poster else {}
            found.append({"episodeid": number, "label": item.label or item.title, "title": item.title,
                          "showtitle": item.showtitle, "season": max(item.season, 0),
                          "episode": max(item.episode, 0), "dateadded": dates[item.file], "plot": item.plot,
                          "file": item.file, "art": art, "thumbnail": art.get("tvshow.poster", "")})
        return {"episodes": found, "limits": {"start": start, "end": start + len(found), "total": len(episodes)}}

    def _count(self, kind, key, unique=None):
        items = [item for item in self.library_items() if item.kind == kind]
        total = len({unique(item) for item in items}) if unique else len(items)
        return {key: [], "limits": {"start": 0, "end": 0, "total": total}}

    def _VideoLibrary_GetTVShows(self, params):
        from ..engine.library import EPISODES
        return self._count(EPISODES, "tvshows", lambda item: item.showtitle)

    def _VideoLibrary_GetEpisodes(self, params):
        from ..engine.library import EPISODES
        return self._count(EPISODES, "episodes")

    def _VideoLibrary_GetMovies(self, params):
        from ..engine.library import MOVIES
        return self._count(MOVIES, "movies")

    def _AudioLibrary_GetAlbums(self, params):
        from ..engine.library import SONGS
        return self._count(SONGS, "albums", lambda item: (item.artist, item.album))

    def _AudioLibrary_GetArtists(self, params):
        from ..engine.library import SONGS
        return self._count(SONGS, "artists", lambda item: item.artist)

    # -- pictures -------------------------------------------------------------------------------
    def picture(self, kodi_path):
        """The local file /image/<kodi_path> names, if it's a picture this box may serve; else None."""
        path = unwrap_image(kodi_path)
        if "://" in path:
            path = self.local_path(path) or ""
        if not path or os.path.splitext(path)[1].lower() not in PICTURES:
            return None
        real = os.path.realpath(path)
        if not any(real == root or real.startswith(root + os.sep) for root in self.roots):
            return None
        return real if os.path.isfile(real) else None


class _Handler(BaseHTTPRequestHandler):
    server_version = "PR7-TV"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        log.debug("sentry api: " + fmt, *args)

    def _send(self, status, body, content_type, head=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def do_POST(self):
        if self.path.split("?")[0].rstrip("/") != "/jsonrpc":
            return self._send(404, b"Not Found", "text/plain")
        try:
            length = int(self.headers.get("Content-Length") or 0)
            request = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            return self._send(200, json.dumps({"jsonrpc": "2.0", "id": None, "error": {
                "code": -32700, "message": "Parse error."}}).encode(), "application/json")
        requests = request if isinstance(request, list) else [request]
        answers = []
        for one in requests:
            result, error = self.server.api.call(str(one.get("method", "")), one.get("params") or {})
            answer = {"jsonrpc": "2.0", "id": one.get("id")}
            answer.update({"error": error} if error else {"result": result})
            answers.append(answer)
        body = json.dumps(answers if isinstance(request, list) else answers[0]).encode("utf-8")
        self._send(200, body, "application/json")

    def _image(self, head):
        if not self.path.startswith("/image/"):
            return self._send(404, b"Not Found", "text/plain", head)
        path = self.server.api.picture(self.path[len("/image/"):])
        if path is None:
            return self._send(404, b"Not Found", "text/plain", head)
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            return self._send(404, b"Not Found", "text/plain", head)
        kind = PICTURES.get(os.path.splitext(path)[1].lower()) or mimetypes.guess_type(path)[0] or "image/jpeg"
        self._send(200, data, kind, head)

    def do_GET(self):
        self._image(head=False)

    def do_HEAD(self):
        self._image(head=True)


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


EVENT_PORT = 9777
PT_ACTION, ACTION_EXECBUILTIN = 0x0A, 0x01


def event_builtin(packet):
    """The builtin in one of Kodi's EventServer packets ("XBMC", 2.0, PT_ACTION with ACTION_EXECBUILTIN: what
    kodi-send and Paragon Transit send), or None."""
    if len(packet) < 33 or packet[:4] != b"XBMC" or packet[4] != 2:
        return None
    kind, length = int.from_bytes(packet[6:8], "big"), int.from_bytes(packet[16:18], "big")
    payload = packet[32:32 + length]
    if kind != PT_ACTION or not payload or payload[0] != ACTION_EXECBUILTIN:
        return None
    return payload[1:].split(b"\0", 1)[0].decode("utf-8", "replace")


def serve_events(on_builtin, port=EVENT_PORT, host=""):
    """Kodi's EventServer, the part Paragon Transit uses: each builtin sent is handed to on_builtin (on this thread).
    None (logged) if the port can't be had."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind((host, port))
    except OSError as error:
        log.warning("event server: can't listen on port %d: %s", port, error)
        return None

    def run():
        while True:
            try:
                packet, _sender = sock.recvfrom(2048)
            except OSError:
                return
            builtin = event_builtin(packet)
            if builtin:
                try:
                    on_builtin(builtin)
                except Exception:                       # noqa: BLE001 - one bad builtin isn't the server
                    log.exception("event server: %s", builtin)
    threading.Thread(target=run, name="event server", daemon=True).start()
    return sock


def serve(api, port=PORT, host=""):
    """The server, answering on its own thread. None (logged) if the port can't be had."""
    try:
        server = _Server((host, port), _Handler)
    except OSError as error:
        log.warning("sentry api: can't listen on port %d: %s", port, error)
        return None
    server.api = api
    threading.Thread(target=server.serve_forever, name="sentry api", daemon=True).start()
    log.info("sentry api: listening on port %d", server.server_address[1])
    return server
