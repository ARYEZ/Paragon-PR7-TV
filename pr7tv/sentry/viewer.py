"""Paragon Sentry's viewer (script.paragonsentry resources/lib/paragon_sentry.py), without Kodi or Qt.

The add-on is a full-screen portrait window (paragon_sentry_window.xml, drawn by qml/Sentry.qml) that polls a
REMOTE Kodi over HTTP JSON-RPC and shows one of four "channels":

  1  now playing: the poster (folder.jpg through Kodi's /image/, HEAD-checked, downloaded to a cache), the
     genre / station art and the channel-number art from Sentry's flags, the resolution / audio flags and the
     title / info read from the Paragon "extended file name" (`1x01 - Title - Show - Genre - 1080 - 6 - DTS -
     None.mkv`); the standby screen when nothing plays; the music layout for audio
  2  system: CPU %, temperature in F, CPU speed, cache level
  3  network / memory: ONLINE / OFFLINE, IP address, memory used %, total memory
  4  the five newest episodes, one every 30 s

Up / Down change channel (wrapping 1..4), Back closes, the number keys as the add-on had them.

`Sentry` keeps the window's controls as the add-on set them (images, labels, window properties) and hands them
to the screen as a plain dict (`view()`). The add-on's quirks are kept (each is noted where it happens): images
it never clears stay as they were, file names it looks for that don't exist leave '' (or the old picture), the
number keys are one off, the plot label is off the screen. What is different, and why:

  * The add-on's force_update fetched on Kodi's GUI thread (the window froze on a page switch while the box
    answered). Here `key()` only changes what it can at once (the channel property, the poster cleared) and
    wakes the poller thread, which fetches.
  * Closing the window stops the poller (the add-on's thread went on polling after the window closed, until
    Kodi quit).
  * Sleeps between retries end at once when the viewer is stopped.
  * Window(10000)'s delayed-check properties are the viewer's own (they were Kodi-global).
  * flags/stations pictures are JPEG copies (same names, .jpg): looked for as the add-on did, then the .jpg.
"""

import base64
import hashlib
import json
import logging
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

log = logging.getLogger("pr7tv.sentry")

HERE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(os.path.dirname(HERE), "ui", "media", "sentry")

NAME = "Paragon Sentry"                     # addon.xml's name: every notification's heading
STATUS_TEXT = "Waiting for media to play on remote Kodi..."   # label 3011 (never shown: <visible>false</visible>)
MAX_CACHE_FILES = 100
MAX_CACHE_SIZE_MB = 50
INTERVALS = {1: 2, 2: 10, 3: 10, 4: 1}      # seconds between polls, per channel
EPISODE_SECONDS = 30                        # channel 4: each episode this long
HOLIDAYS = ["Christmas", "Thanksgiving", "Halloween"]
CODENAMES = {"13": "Gotham", "14": "Helix", "15": "Isengard", "16": "Jarvis", "17": "Krypton", "18": "Leia",
             "19": "Matrix", "20": "Nexus", "21": "Omega", "22": "Piers"}
SYSTEM_LABELS = ["System.CPUUsage", "System.CpuFrequency", "System.CoreUsage(0)", "System.Memory(free)",
                 "System.Memory(used)", "System.Memory(total)", "Network.IPAddress", "System.FriendlyName",
                 "System.BuildVersion", "System.Date", "System.Time", "System.FreeSpace", "System.TotalSpace",
                 "System.ScreenResolution"]

# The window's controls the add-on sets, by the names view() gives them (the XML's ids alongside).
IMAGES = {"background": 1000, "genre": 3001, "poster": 3002, "logo": 3003, "flag_channels": 3004,
          "flag_codec": 3005, "flag_resolution": 3006, "number": 3013, "album": 3014, "stats": 3031}
LABELS = {"title": 3008, "info": 3010, "cpu_label": 3015, "ram_label": 3016, "disk_label": 3017,
          "cpu": 3018, "temperature": 3019, "speed": 3020, "temp_label": 3021, "cache": 3022,
          "network": 3023, "ip": 3024, "memory": 3025, "memory_total": 3026,
          "date_added": 3027, "season_episode": 3028, "episode_title": 3029, "plot": 3030}


# ---------------------------------------------------------------------------------------------------------
# The add-on's module functions and the formats its channels use

def parse_extended_filename(filename):
    """The add-on's parse_extended_filename: a Paragon file name's parts.

    TV:    SSxEE - Episode Title - Show Title - Genre - Resolution - Audio Channels - Audio Codec - Holiday.ext
    Movie: Title - Mpaa Rating - Genre - Resolution - Audio Channels - Audio Codec - Holiday.ext
    Audio: Artist - Title - Album - Genre - Year - Audio Codec - Bitrate.ext (7+ parts, year and bitrate digits)
    """
    parts = os.path.splitext(filename)[0].split(" - ")
    is_tv_show = bool(parts and re.match(r'^\d+x\d+$', parts[0]))
    is_audio = not is_tv_show and len(parts) >= 7 and parts[4].isdigit() and parts[6].isdigit()
    if is_tv_show:
        fields = ["episode_title", "show_title", "genre", "resolution", "audio_channels", "audio_codec", "holiday"]
        result = {"content_type": "tvshow", "season": None, "episode": None}
    elif is_audio:
        fields = ["artist", "title", "album", "genre", "year", "audio_codec", "bitrate"]
        result = {"content_type": "audio"}
    else:
        fields = ["title", "mpaa", "genre", "resolution", "audio_channels", "audio_codec", "holiday"]
        result = {"content_type": "movie"}
    for field in fields:
        result[field] = None
    if len(parts) < 2:
        return result
    if is_tv_show:
        season_parts = parts[0].split("x")
        if len(season_parts) == 2:
            result["season"], result["episode"] = int(season_parts[0]), int(season_parts[1])
        values = parts[1:]
    else:
        values = parts
    for field, value in zip(fields, values):
        result[field] = value.strip()
    return result


def _set_streams(item, kind, values):
    """apply_extended_filename_metadata's streamdetails edits (kept: the item is the add-on's to change)."""
    details = item.get("streamdetails")
    if not isinstance(details, dict):
        item["streamdetails"] = {kind: [dict(values)]}
    elif kind not in details or not details[kind]:
        details[kind] = [dict(values)]
    else:
        for stream in details[kind]:
            stream.update(values)


def apply_extended_filename_metadata(player_state, metadata):
    """The add-on's apply_extended_filename_metadata: the file name's title / info text / genre / holiday into
    `metadata` (and resolution / audio into the item's streamdetails, which nothing reads). A channel count
    that isn't a number raises ValueError, as it did (update_display then stops there)."""
    if not player_state or not isinstance(player_state, dict) or "item" not in player_state:
        return metadata
    item = player_state["item"]
    file_path = item.get("file", "")
    if not file_path:
        return metadata
    filename = os.path.basename(file_path)
    if filename.count(" - ") < 2:
        return metadata
    info = parse_extended_filename(filename)
    content_type = info.get("content_type", "movie")
    if content_type == "tvshow":
        if info["season"] is not None and info["episode"] is not None:
            metadata["title"] = info["episode_title"]
            if info["show_title"]:
                metadata["show_title"] = info["show_title"]
            metadata["season"], metadata["episode"] = info["season"], info["episode"]
            metadata["custom_info_text"] = f"Season {info['season']} - Episode {info['episode']}"
    elif content_type == "audio":
        for field in ("title", "artist", "album", "year", "audio_codec", "bitrate"):
            metadata[field] = info[field]
        metadata["custom_info_text"] = f"{info['artist']} - {info['album']} ({info['year']})"
    elif info["title"]:
        metadata["title"] = info["title"]
        if info["mpaa"]:
            metadata["mpaa"] = info["mpaa"]
            metadata["custom_info_text"] = f"Rating: {info['mpaa']}"
    if info.get("genre"):
        metadata["genre"] = info["genre"]
        if "genre" not in item or not item["genre"]:
            item["genre"] = [info["genre"]]
    if content_type in ("tvshow", "movie"):
        if info.get("holiday") and info.get("holiday") != "None":
            metadata["holiday"] = info["holiday"]
        sizes = {"2160": (3840, 2160), "4k": (3840, 2160), "4K": (3840, 2160), "1080": (1920, 1080),
                 "720": (1280, 720), "480": (720, 480)}
        if info.get("resolution") in sizes:
            width, height = sizes[info["resolution"]]
            _set_streams(item, "video", {"width": width, "height": height})
        if info.get("audio_channels"):
            _set_streams(item, "audio", {"channels": int(float(info["audio_channels"]))})
        if info.get("audio_codec"):
            _set_streams(item, "audio", {"codec": info["audio_codec"]})
    elif content_type == "audio":
        if info.get("bitrate"):
            metadata["bitrate_info"] = f"{info['bitrate']} kbps"
        if info.get("audio_codec"):
            metadata["audio_codec"] = info["audio_codec"]
        if info.get("year"):
            metadata["year"] = info["year"]
    return metadata


def kodi_version_with_codename(build_version):
    """"17.6 Git:a9a7a20" -> "17.6 Krypton" (get_kodi_version_with_codename)."""
    if not build_version:
        return "Unknown"
    try:
        version_number = build_version.split()[0]
        codename = CODENAMES.get(version_number.split('.')[0], "")
        return f"{version_number} {codename}" if codename else version_number
    except Exception:
        return build_version


def cpu_label(cpu_usage_raw):
    """Channel 2's CPU: the average of every "CPUn: x%" in System.CPUUsage, whole, with "%" ("0%" if none)."""
    numbers = re.findall(r':\s*(\d+\.?\d*)\s*%', cpu_usage_raw)
    usage = str(int(sum(float(x) for x in numbers) / len(numbers))) if numbers else "0"
    return f"{usage}%"


def fahrenheit(cpu_temp):
    """get_cpu_temperature's reading of System.CPUTemperature: the first number; Celsius (said "°C" and under
    80) becomes Fahrenheit, anything else is taken as Fahrenheit already; whole degrees. None if no number."""
    if not cpu_temp:
        return None
    match = re.search(r'(\d+\.?\d*)', cpu_temp)
    if not match:
        return None
    value = float(match.group(1))
    if value < 80 and '°C' in cpu_temp:
        return int((value * 9 / 5) + 32)
    return int(value)


def temperature_label(degrees):
    return f"{degrees}°F" if degrees is not None else "N/A"


def speed_label(cpu_speed_raw):
    if "MHz" in cpu_speed_raw or "GHz" in cpu_speed_raw:
        return cpu_speed_raw.strip()
    if cpu_speed_raw.lower() == "busy":
        return "BUSY"
    return cpu_speed_raw


def memory_value(mem_str):
    """'2030MB' -> 2030.0 (parse_memory_value: the digits and points; 0 if none)."""
    try:
        clean = ''.join(c for c in mem_str if c.isdigit() or c == '.')
        return float(clean) if clean else 0
    except Exception:
        return 0


def memory_percent_label(used, total):
    used, total = memory_value(used), memory_value(total)
    return f"{int((used / total) * 100) if total > 0 else 0}%"


def memory_total_label(total):
    value = memory_value(total)
    return f"{value / 1024:.1f} GB" if value >= 1024 else f"{int(value)} MB"


def date_added_label(date_added_raw):
    """Channel 4's date: "2025-10-09 15:30:00" -> "Oct 09, 2025"; anything else: its first word."""
    if not date_added_raw:
        return "Unknown"
    try:
        return datetime.strptime(date_added_raw, "%Y-%m-%d %H:%M:%S").strftime("%b %d, %Y")
    except Exception:
        return date_added_raw.split()[0]


def season_episode_label(season, episode):
    return f"S{season:02d}E{episode:02d}"


def image_url(base, path):
    """Kodi's image proxy address for a file: image://<path quoted>, quoted again, after /image/."""
    return base + urllib.parse.quote(f"image://{urllib.parse.quote(path, safe='')}", safe='')


def folder_jpg_path(file_path):
    """get_artwork_urls' folder.jpg: the show's folder for a file in a season folder, else the file's own."""
    folder_parts = "/".join(file_path.split("/")[:-1]).split("/")
    last_folder = folder_parts[-1] if folder_parts else ""
    if (last_folder.lower().startswith("season ") or last_folder.lower() == "season"
            or re.match(r'^s\d+$', last_folder.lower())):
        return "/".join(folder_parts[:-1]) + "/folder.jpg"
    return "/".join(folder_parts) + "/folder.jpg"


def genre_variations(genre):
    clean = genre.lower().replace('-', ' ').replace('&', 'and')
    return [f"{clean}.png", f"{clean.replace(' ', '')}.png", f"{clean.title()}.png",
            f"{clean.title().replace(' ', '')}.png"]


def connection_advice(connection_error):
    """run()'s OK dialog text after three failed tries."""
    advice = ""
    if connection_error:
        if "Connection refused" in connection_error:
            advice = ("1. Make sure the remote Kodi is running\n2. Check if the JSON-RPC API is enabled in Settings > "
                      "Services > Control\n3. Verify the port is correct (default: 8080)")
        elif "No route to host" in connection_error or "getaddrinfo failed" in connection_error:
            advice = ("1. Check if the IP address is correct\n2. Make sure both Kodi instances are on the same "
                      "network\n3. Check firewall settings on the remote device")
        elif "timed out" in connection_error:
            advice = ("1. The remote Kodi might be busy\n2. Try increasing the connection timeout\n3. Check network "
                      "speed between devices")
        elif "Unauthorized" in connection_error or "401" in connection_error:
            advice = "1. Check username and password\n2. Ensure the user has sufficient permissions"
        else:
            advice = ("1. Check network connectivity\n2. Ensure JSON-RPC is enabled on remote Kodi\n3. Verify IP and "
                      "port settings")
    return f"Could not connect to remote Kodi.\n\nTroubleshooting tips:\n{advice}"


# ---------------------------------------------------------------------------------------------------------

class Sentry:
    """ParagonSentryViewer + its window's controls.

    ip / port / username / password: the add-on's settings (port '' -> 8080; Basic auth only when both the
    username and the password are set). data_dir: viewer_state.json and the image cache (data_dir/cache).
    media_dir: Sentry's pictures (PR7-TV's copy). opener(request, timeout): urllib.request.urlopen by default.
    clock: time.time. sleep(seconds): the retry pauses (default: a wait that ends when stopped). wake(): called
    (on the poller thread) when the view or the notifications changed, so the app can redraw.
    """

    def __init__(self, ip, port="8080", username="", password="", data_dir=None, media_dir=MEDIA,
                 opener=None, clock=time.time, sleep=None, wake=None):
        self.ip = (ip or "").strip()
        self.port = str(port).strip() if port not in (None, "", 0) else "8080"
        self.username, self.password = username or "", password or ""
        self.data_dir = data_dir or os.path.join(os.path.expanduser("~"), ".pr7tv-sentry")
        self.cache_dir = os.path.join(self.data_dir, "cache")
        self.state_file = os.path.join(self.data_dir, "viewer_state.json")
        self.media_dir = media_dir
        self._opener = opener or urllib.request.urlopen
        self._clock = clock
        self._sleep_fn = sleep
        self._wake_fn = wake

        self._lock = threading.RLock()
        self._stopping = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self._force = False
        self._notes = []
        self._dialog = None
        self._state = "idle"           # idle / connecting / open / failed / closed
        self._open = False

        # the window's controls, as the XML starts them
        self._images = {name: "" for name in IMAGES}
        self._images["background"] = self.media("VIDEO 3RD SCREEN INFO BG.png")
        self._labels = {name: "" for name in LABELS}
        self._props = {}
        self._status_visible = False

        # ParagonSentryViewer.__init__
        self.previous_player_state = None
        self.previous_item_id = None
        self.update_counter = 0
        self.current_channel = 1
        self.last_channel_update = 0
        self.connection_timeout = 10
        self.backoff_factor = 1.5
        self.max_reconnect_attempts = 10
        self.reconnect_delay = 60
        self.recent_episodes = []
        self.current_episode_index = 0
        self.last_episode_change = 0
        self._delayed_check = None
        self._delayed_check_30s = None
        self._connection_errors = 0
        self._reconnect_attempts = 0
        for folder in (self.cache_dir, self.data_dir):
            try:
                os.makedirs(folder, exist_ok=True)
            except OSError as error:
                log.warning("sentry: can't make %s: %s", folder, error)
        self.image_base = f"http://{self.ip}:{self.port}/image/"
        self.json_rpc_url = f"http://{self.ip}:{self.port}/jsonrpc" if self.ip else None
        if self.username and self.password:
            token = base64.b64encode(f"{self.username}:{self.password}".encode("utf-8")).decode("utf-8")
            self.auth_header = f"Basic {token}"
        else:
            self.auth_header = None

    # -- what the app uses ---------------------------------------------------------------------------------

    def start(self):
        """Connect (the add-on's run(): a notification, up to three tries) and, if that works, open the window
        and poll. Returns at once: all of it runs on the viewer's thread."""
        if self._thread and self._thread.is_alive():
            return
        self._stopping.clear()
        self._wake.clear()
        self._thread = threading.Thread(target=self._run, name="sentry", daemon=True)
        self._thread.start()

    def stop(self, wait=0.0):
        """Stop polling and close the window. `wait`: seconds to wait for the thread (0: don't; it may be in the
        middle of a request, which ends by its own timeout, and then stops)."""
        self._stopping.set()
        self._wake.set()
        with self._lock:
            if self._open or self._state in ("idle", "connecting"):
                self._state = "closed"
            self._open = False
        thread = self._thread
        if wait and thread and thread is not threading.current_thread():
            thread.join(wait)

    @property
    def running(self):
        return bool(self._thread and self._thread.is_alive())

    def key(self, name):
        """A key on the window (onAction): "up" / "down" change channel, "back" closes, "digit0".."digit9" are the
        number keys. True when the window closed. Never waits for the network: the poller fetches."""
        if name == "back":                                  # ACTION_PARENT_DIR / PREVIOUS_MENU / NAV_BACK
            self.stop()
            self._changed()
            return True
        if name == "up":
            self.switch_channel(1)
        elif name == "down":
            self.switch_channel(-1)
        elif name.startswith("digit") and name[5:].isdigit():
            # REMOTE_0..9 are actions 58..67; the add-on took 58 for "1": key 0 -> channel 1, key 1 -> channel 2,
            # and only those two ("Only channels 1 and 2 exist (for now)")
            channel_number = int(name[5:]) + 1
            if channel_number in (1, 2):
                with self._lock:
                    self.current_channel = channel_number
                self.force_update()
        return False

    def view(self):
        """What the window shows, as a plain dict (see qml/Sentry.qml):

        open, state ("connecting" / "open" / "failed" / "closed"), channel (1-4, the viewer's), CurrentChannel
        (the window property the XML's groups go by: "" on channel 1), channel2 / channel3 / channel4 (those
        groups shown), IsMusic / IsExtendedAudio, has_audio (the LOCAL Player.HasAudio for the CD art: False),
        status / status_visible (label 3011), every image by name (local file paths, '' = none) and every label.
        """
        with self._lock:
            channel_property = self._props.get("CurrentChannel", "")
            out = {"open": self._open, "state": self._state, "channel": self.current_channel,
                   "CurrentChannel": channel_property, "channel2": channel_property == "2",
                   "channel3": channel_property == "3", "channel4": channel_property == "4",
                   "IsMusic": bool(self._props.get("IsMusic")), "IsExtendedAudio": bool(self._props.get("IsExtendedAudio")),
                   "has_audio": False, "status": STATUS_TEXT, "status_visible": self._status_visible}
            out.update(self._images)
            out.update(self._labels)
            return out

    def notifications(self):
        """The notifications waiting to be shown, oldest first: [(heading, message, seconds)]; taken."""
        with self._lock:
            notes, self._notes = self._notes, []
            return notes

    def dialog(self):
        """The OK dialog to show, once: (heading, message) after the connection check failed; else None."""
        with self._lock:
            dialog, self._dialog = self._dialog, None
            return dialog

    # -- the window's controls -----------------------------------------------------------------------------

    def media(self, *parts):
        return os.path.join(self.media_dir, *parts)

    def _set_image(self, name, path):
        with self._lock:
            self._images[name] = path or ""

    def _set_label(self, name, text):
        with self._lock:
            self._labels[name] = "" if text is None else str(text)

    def _set_property(self, name, value):
        with self._lock:
            self._props[name] = value

    def _clear_property(self, name):
        with self._lock:
            self._props.pop(name, None)

    def _set_status_visible(self, visible):
        with self._lock:
            self._status_visible = visible

    def _image_if_exists(self, name, path, fallback=''):
        self._set_image(name, path if os.path.exists(path) else fallback)

    def _station(self, path):
        """A flags/stations picture: the add-on's .png name, else the .jpg copy PR7-TV ships; None if neither."""
        if os.path.exists(path):
            return path
        jpg = os.path.splitext(path)[0] + ".jpg"
        return jpg if os.path.exists(jpg) else None

    def _notify(self, message, seconds=5):
        with self._lock:
            self._notes.append((NAME, message, seconds))
        self._changed()

    def _changed(self):
        if self._wake_fn:
            try:
                self._wake_fn()
            except Exception:
                log.exception("sentry: wake")

    def _sleep(self, seconds):
        """A pause; True if the viewer was stopped meanwhile."""
        if self._sleep_fn:
            self._sleep_fn(seconds)
            return self._stopping.is_set()
        return self._stopping.wait(seconds)

    # -- the thread ----------------------------------------------------------------------------------------

    def _run(self):
        try:
            if not self.json_rpc_url:
                with self._lock:
                    self._state = "failed"
                self._notify("Remote Kodi IP not configured. Please check settings.")
                return
            if not self.connect():
                return
            self.open_window()
            while True:
                self._wake.clear()
                if self._stopping.is_set():
                    break
                if self._take_force():
                    self._forced()
                    wait = INTERVALS.get(self.current_channel, 2)
                else:
                    wait = self.poll_once()
                self._changed()
                if wait is None or self._stopping.is_set():
                    break
                if wait:
                    self._wake.wait(wait)
        except Exception:
            log.exception("sentry: the viewer stopped")
        finally:
            log.info("sentry: update thread stopped")

    def connect(self):
        """run()'s check before the window opens: JSONRPC.Ping, then Player.GetActivePlayers, three tries 2 s
        apart. False (and the OK dialog's text queued) if it never answered."""
        with self._lock:
            self._state = "connecting"
        self._notify("Connecting to remote Kodi...", 3)
        connected, connection_error = False, None
        for retry in range(3):
            try:
                test_result = self.execute_json_rpc("JSONRPC.Ping")
                if test_result and test_result.get("result") == "pong":
                    player_test = self.execute_json_rpc("Player.GetActivePlayers")
                    if player_test and "result" in player_test:
                        connected = True
                        break
                    connection_error = "Can ping but not access player info. Check permissions."
                elif test_result and "error" in test_result:
                    connection_error = f"JSON-RPC error: {test_result['error'].get('message', 'Unknown error')}"
                else:
                    connection_error = "Failed to ping remote Kodi."
            except Exception as error:
                connection_error = str(error)
            if self._sleep(2):
                return False
        if not connected:
            log.error("sentry: failed to connect to remote Kodi: %s", connection_error)
            with self._lock:
                self._state = "failed"
                self._dialog = ("Connection Error", connection_advice(connection_error))
            self._changed()
            return False
        return True

    def open_window(self):
        """onInit: the window is up (status label set visible, which its <visible>false</visible> overrides),
        the saved state read back, polling starts."""
        with self._lock:
            if self._stopping.is_set():
                return
            self._open, self._state = True, "open"
        self._set_status_visible(True)
        self.restore_state()
        self._changed()

    def _take_force(self):
        with self._lock:
            force, self._force = self._force, False
            return force

    def poll_once(self):
        """One turn of update_thread_function (without its pause): seconds to pause next, 0 to go round at
        once, None to stop."""
        try:
            self.is_remote_playing()                     # asked every turn, its answer unused (as it was)
            if self.check_for_updates():
                self._connection_errors = 0
                self._reconnect_attempts = 0
        except Exception as error:
            self._connection_errors += 1
            log.error("sentry: error during update: %s", error)
            if self._connection_errors >= 5:
                self._connection_errors = 0
                self._reconnect_attempts += 1
                if self._reconnect_attempts <= self.max_reconnect_attempts:
                    self._notify(f"Reconnecting to remote Kodi... Attempt {self._reconnect_attempts}", 3)
                    if self._sleep(min(self.reconnect_delay * self._reconnect_attempts, 300)):
                        return None
                    try:
                        self.json_rpc_url = f"http://{self.ip}:{self.port}/jsonrpc"
                        test_result = self.execute_json_rpc("JSONRPC.Ping")
                        if test_result and test_result.get("result") == "pong":
                            self._notify("Reconnected to remote Kodi", 3)
                            return 0
                    except Exception as reconnect_error:
                        log.error("sentry: reconnection failed: %s", reconnect_error)
                else:
                    self._notify("Connection failed. Displaying standby screen.", 5)
                    self.update_display(None)
                    self._reconnect_attempts = 0
                    if self._sleep(300):
                        return None
                    return 0
        return INTERVALS.get(self.current_channel, 2)

    # -- channels ------------------------------------------------------------------------------------------

    def switch_channel(self, direction):
        with self._lock:
            new_channel = self.current_channel + direction
            if new_channel > 4:
                new_channel = 1
            elif new_channel < 1:
                new_channel = 4
            self.current_channel = new_channel
            self.last_channel_update = 0
        self.force_update()

    def force_update(self):
        """The add-on's force_update, split: the window property (and channel 1's poster cleared) now, on the
        caller's thread; the fetch on the poller's (`_forced`), woken at once."""
        with self._lock:
            self.last_channel_update = 0
            if self.current_channel == 1:
                self._props.pop("CurrentChannel", None)
                self._images["poster"] = ""
            else:
                self._props["CurrentChannel"] = str(self.current_channel)
            self._force = True
        self._wake.set()
        self._changed()

    def _forced(self):
        try:
            if self.current_channel == 1:
                player_state = self.get_current_player_state()
                self.update_display(player_state)
                self.previous_player_state = player_state
            elif self.current_channel == 2:
                self.update_channel_2()
            elif self.current_channel == 3:
                self.update_channel_3()
            elif self.current_channel == 4:
                self.update_channel_4()
        except Exception as error:
            log.error("sentry: forced update: %s", error)

    def check_for_updates(self):
        current_time = self._clock()
        if current_time - self.last_channel_update < INTERVALS.get(self.current_channel, 2):
            return False
        self.last_channel_update = current_time
        channel = self.current_channel
        if channel == 1:
            self.update_counter += 1
            if self.update_counter >= 15:                # every 15th check: a full refresh
                self.update_counter = 0
                player_state = self.get_current_player_state()
                self.update_display(player_state)
                self.previous_player_state = player_state
                self.save_state()
                return True
            # 10 s and 30 s after a new item started: look again (fuller metadata)
            if self._delayed_check is not None:
                try:
                    if self._clock() - self._delayed_check > 10:
                        delayed_player_state = self.get_current_player_state()
                        if delayed_player_state:
                            self.update_display(delayed_player_state)
                        self._delayed_check = None
                except Exception as error:
                    log.error("sentry: delayed check: %s", error)
                    self._delayed_check = None
            if self._delayed_check_30s is not None:
                try:
                    if self._clock() - self._delayed_check_30s > 30:
                        delayed_player_state = self.get_current_player_state()
                        if delayed_player_state:
                            self.update_display(delayed_player_state)
                        self._delayed_check_30s = None
                except Exception as error:
                    log.error("sentry: 30 s delayed check: %s", error)
                    self._delayed_check_30s = None
            player_state = self.get_current_player_state()
            state_changed = False
            if self.previous_player_state is None:
                state_changed = True                     # (also when nothing played last time)
            elif (player_state is None) != (self.previous_player_state is None):
                state_changed = True
            elif player_state is not None:
                # the file is the item: previous_item_id is only ever set here (a restored one is a JSON list,
                # never equal to this tuple: the first comparison after a start always says "changed")
                current_id = ("file", player_state["item"].get("file", ""))
                if current_id != self.previous_item_id:
                    state_changed = True
                    self.previous_item_id = current_id
            if state_changed:
                self.update_display(player_state)
                self.previous_player_state = player_state
                self.save_state()
                if player_state and player_state["item"].get("file"):
                    now = self._clock()
                    self._delayed_check = self._delayed_check_30s = now
                if self.update_counter % 5 == 0:
                    self.cleanup_cache()
            return state_changed
        if channel == 2:
            self.update_channel_2()
        elif channel == 3:
            self.update_channel_3()
        elif channel == 4:
            self.update_channel_4()
        return True

    # -- JSON-RPC ------------------------------------------------------------------------------------------

    def execute_json_rpc(self, method, params=None, retry_count=0, max_retries=3):
        """POST to /jsonrpc. A JSON-RPC error or a network error (URLError / timeout) is tried again up to three
        times, 2, 4, 6 s apart, each time with a longer timeout (10 s x 1.5^n). After the last: the error
        answer, or None for a network error. Anything else (a dropped connection while reading the answer, an
        answer that isn't JSON) raises, as it did: the poller counts those."""
        if params is None:
            params = {}
        data = {"jsonrpc": "2.0", "method": method, "params": params, "id": 1}
        current_timeout = self.connection_timeout * (self.backoff_factor ** retry_count)
        try:
            headers = {"Content-Type": "application/json"}
            if self.auth_header:
                headers["Authorization"] = self.auth_header
            request = urllib.request.Request(self.json_rpc_url, data=json.dumps(data).encode('utf-8'), headers=headers)
            response = self._opener(request, timeout=current_timeout)
            try:
                response_data = response.read().decode('utf-8')
            finally:
                _close(response)
            json_response = json.loads(response_data)
            if "error" in json_response:
                error = json_response["error"]
                log.error("sentry: JSON-RPC error for %s: %s", method, error)
                if retry_count < max_retries:
                    retry_count += 1
                    if self._sleep(retry_count * 2):
                        return json_response
                    return self.execute_json_rpc(method, params, retry_count, max_retries)
            return json_response
        except (urllib.error.URLError, socket.timeout) as error:
            log.error("sentry: connection error for %s: %s (attempt %d/%d)", method, error, retry_count + 1,
                      max_retries + 1)
            if retry_count < max_retries:
                retry_count += 1
                if self._sleep(retry_count * 2):
                    return None
                return self.execute_json_rpc(method, params, retry_count, max_retries)
            return None

    def is_remote_playing(self):
        result = self.execute_json_rpc("Player.GetActivePlayers")
        return bool(result and "result" in result and result["result"])

    def get_current_player_state(self):
        result = self.execute_json_rpc("Player.GetActivePlayers")
        if not result or not result.get("result"):
            return None
        players = result["result"]
        if not players:
            return None
        player_id, player_type = players[0]["playerid"], players[0]["type"]
        player_info = self.execute_json_rpc("Player.GetProperties", {
            "playerid": player_id,
            "properties": ["speed", "time", "totaltime", "position", "percentage", "currentaudiostream",
                           "subtitleenabled"]})
        if not player_info or "result" not in player_info:
            return None
        item_info = self.execute_json_rpc("Player.GetItem", {"playerid": player_id,
                                                             "properties": ["title", "file", "streamdetails"]})
        if not item_info or "result" not in item_info or "item" not in item_info.get("result", {}):
            return None
        return {"player": player_info["result"], "item": item_info["result"]["item"], "player_id": player_id,
                "player_type": player_type}

    def get_system_info(self):
        try:
            system_info = {}
            info_labels = self.execute_json_rpc("XBMC.GetInfoLabels", {"labels": SYSTEM_LABELS})
            if info_labels and "result" in info_labels:
                system_info.update(info_labels["result"])
            return system_info
        except Exception as error:
            log.error("sentry: system info: %s", error)
            return {}

    def get_cpu_temperature(self):
        try:
            temp_info = self.execute_json_rpc("XBMC.GetInfoLabels", {"labels": ["System.CPUTemperature"]})
            if temp_info and "result" in temp_info:
                return fahrenheit(temp_info["result"].get("System.CPUTemperature", ""))
            return None
        except Exception as error:
            log.error("sentry: CPU temperature: %s", error)
            return None

    def get_cache_level(self):
        try:
            players_result = self.execute_json_rpc("Player.GetActivePlayers")
            if not players_result or "result" not in players_result or not players_result["result"]:
                return None
            cache_info = self.execute_json_rpc("XBMC.GetInfoLabels", {"labels": ["Player.CacheLevel",
                                                                                 "Player.Progress"]})
            if cache_info and "result" in cache_info:
                cache_level = cache_info["result"].get("Player.CacheLevel", "0")
                progress = cache_info["result"].get("Player.Progress", "0")
                try:
                    cache_percent = int(cache_level) if cache_level else 0
                    progress_percent = int(progress) if progress else 0
                except ValueError:
                    cache_percent = progress_percent = 0
                return {'cache_level': cache_percent, 'progress': progress_percent}
            return None
        except Exception as error:
            log.error("sentry: cache level: %s", error)
            return None

    def get_recent_episodes(self):
        try:
            result = self.execute_json_rpc("VideoLibrary.GetRecentlyAddedEpisodes", {
                "limits": {"end": 5},
                "properties": ["title", "showtitle", "season", "episode", "dateadded", "thumbnail", "art", "plot",
                               "file"]})
            if result and "result" in result and "episodes" in result["result"]:
                return result["result"]["episodes"]
            return []
        except Exception as error:
            log.error("sentry: recent episodes: %s", error)
            return []

    # -- channel 2, 3, 4 -----------------------------------------------------------------------------------

    def update_channel_2(self):
        try:
            self._set_property("CurrentChannel", "2")
            system_info = self.get_system_info()
            if not system_info:
                return
            self._image_if_exists("background", self.media('VIDEO 3RD SCREEN INFO BG.png'),
                                  self._images["background"])
            self._set_status_visible(False)
            self._set_image("album", '')
            self._image_if_exists("poster", self.media('channel2_stats_bg.png'))
            self._image_if_exists("genre", self.media('channel2_system.png'))
            self._image_if_exists("number", self.media('channel_2.png'))
            system_name = system_info.get("System.FriendlyName", "Unknown System")
            kodi_version = kodi_version_with_codename(system_info.get("System.BuildVersion", "Unknown"))
            self._set_label("cpu", cpu_label(system_info.get("System.CPUUsage", "0%")))
            self._set_label("temperature", temperature_label(self.get_cpu_temperature()))
            self._set_label("speed", speed_label(system_info.get("System.CpuFrequency", "Unknown")))
            cache_data = self.get_cache_level()
            self._set_label("cache", f"{cache_data.get('cache_level', 0)}%" if cache_data else "N/A")
            self._set_label("title", system_name)
            self._set_label("info", kodi_version)
            # flags/system/cpu.png, temp.png, speed.png: not in the add-on (only xxxcpu.png and the like): ''
            cpu_badge = self.media('flags', 'system', 'cpu.png')
            self._image_if_exists("flag_resolution", cpu_badge)
            temp_badge = self.media('flags', 'system', 'temp.png')
            self._set_image("flag_channels", temp_badge if os.path.exists(temp_badge)
                            else cpu_badge if os.path.exists(cpu_badge) else '')
            speed_badge = self.media('flags', 'system', 'speed.png')
            self._set_image("flag_codec", speed_badge if os.path.exists(speed_badge)
                            else cpu_badge if os.path.exists(cpu_badge) else '')
        except Exception as error:
            log.exception("sentry: channel 2: %s", error)

    def update_channel_3(self):
        try:
            self._set_property("CurrentChannel", "3")
            system_info = self.get_system_info()
            if not system_info:
                return
            self._image_if_exists("background", self.media('VIDEO 3RD SCREEN INFO BG.png'),
                                  self._images["background"])
            self._set_status_visible(False)
            self._set_image("album", '')
            self._image_if_exists("poster", self.media('channel3_stats_bg.png'))
            self._image_if_exists("genre", self.media('channel3_network.png'))
            self._image_if_exists("number", self.media('channel_3.png'))
            ip_address = system_info.get("Network.IPAddress", "")
            status_display = "ONLINE" if ip_address and ip_address != "0.0.0.0" else "OFFLINE"
            self._set_label("network", status_display)
            self._set_label("ip", ip_address if ip_address else "0.0.0.0")
            try:
                self._set_label("memory", memory_percent_label(system_info.get("System.Memory(used)", "0"),
                                                               system_info.get("System.Memory(total)", "0")))
            except Exception:
                self._set_label("memory", "N/A")
            try:
                self._set_label("memory_total", memory_total_label(system_info.get("System.Memory(total)", "0MB")))
            except Exception:
                self._set_label("memory_total", "N/A")
            self._set_label("title", system_info.get("System.FriendlyName", "Unknown System"))
            self._set_label("info", kodi_version_with_codename(system_info.get("System.BuildVersion", "Unknown")))
            # flags/network/* and flags/system/ram.png: not in the add-on: ''
            flags = self.media('flags')
            net_badge = os.path.join(flags, 'network', 'connected.png' if status_display == "ONLINE"
                                     else 'disconnected.png')
            fallback_net = os.path.join(flags, 'network', 'network.png')
            self._set_image("flag_resolution", net_badge if os.path.exists(net_badge)
                            else fallback_net if os.path.exists(fallback_net) else '')
            ip_badge = os.path.join(flags, 'network', 'ip.png')
            self._set_image("flag_channels", ip_badge if os.path.exists(ip_badge)
                            else fallback_net if os.path.exists(fallback_net) else '')
            self._image_if_exists("flag_codec", os.path.join(flags, 'system', 'ram.png'))
        except Exception as error:
            log.exception("sentry: channel 3: %s", error)

    def update_channel_4(self):
        try:
            self._set_property("CurrentChannel", "4")
            # fetched once: the list is kept for as long as it isn't empty (the add-on never refreshed it)
            if not self.recent_episodes:
                self.recent_episodes = self.get_recent_episodes()
                self.current_episode_index = 0
                self.last_episode_change = self._clock()
            background = self.media('VIDEO 3RD SCREEN INFO BG.png')
            if not self.recent_episodes:
                self._set_label("date_added", "NO RECENT")
                self._set_label("season_episode", "EPISODES")
                self._set_label("episode_title", "FOUND")
                self._set_label("plot", "")
                self._image_if_exists("background", background, self._images["background"])
                self._set_status_visible(False)
                self._set_image("album", '')
                self._set_image("poster", '')
                return
            current_time = self._clock()
            if current_time - self.last_episode_change >= EPISODE_SECONDS:
                self.current_episode_index = (self.current_episode_index + 1) % len(self.recent_episodes)
                self.last_episode_change = current_time
            episode = self.recent_episodes[self.current_episode_index]
            self._image_if_exists("background", background, self._images["background"])
            self._set_status_visible(False)
            self._set_image("album", '')
            show_title = episode.get("showtitle", "")
            file_path = episode.get("file", "")
            genre = None
            if file_path:
                filename = os.path.basename(file_path)
                if " - " in filename:
                    parts = os.path.splitext(filename)[0].split(" - ")
                    if len(parts) >= 4 and "x" in parts[0]:
                        genre = parts[3].strip()
            genre_artwork_path = None
            if genre:
                stations = self.media('flags', 'stations', 'television')
                for variation in genre_variations(genre):
                    genre_artwork_path = self._station(os.path.join(stations, variation))
                    if genre_artwork_path:
                        break
            # channel4_recent.png and channel_4.png: not in the add-on: ''
            self._set_image("genre", genre_artwork_path or (self.media('channel4_recent.png')
                                                            if os.path.exists(self.media('channel4_recent.png')) else ''))
            self._image_if_exists("number", self.media('channel_4.png'))
            poster_url = None
            art = episode.get("art") or {}
            for poster_type in ["tvshow.poster", "season.poster", "poster"]:
                if art.get(poster_type):
                    poster_url = art[poster_type]
                    break
            if not poster_url and episode.get("thumbnail"):
                poster_url = episode["thumbnail"]
            fallback_poster = self.media('fallback_tvshow.jpg')
            if poster_url:
                if not poster_url.startswith("http"):
                    # Kodi's art is already "image://..."; the add-on wrapped it again (image://image%3A...):
                    # kept, so a box that doesn't answer that gets the fallback poster, as the boxes did
                    poster_url = image_url(self.image_base, poster_url)
                local_poster = self.download_and_cache_image(poster_url, "episode_poster")
                if local_poster:
                    self._set_image("poster", local_poster)
                elif os.path.exists(fallback_poster):
                    self._set_image("poster", fallback_poster)
            elif os.path.exists(fallback_poster):
                self._set_image("poster", fallback_poster)
            self._image_if_exists("stats", self.media('channel4_stats_bg.png'))
            self._set_label("date_added", date_added_label(episode.get("dateadded", "")))
            self._set_label("season_episode", season_episode_label(episode.get("season", 0), episode.get("episode", 0)))
            self._set_label("episode_title", episode.get("title", "Unknown Episode"))
            self._set_label("plot", episode.get("plot", "No plot available"))
            self._set_label("title", show_title)
            self._set_label("info", f"Episode {self.current_episode_index + 1} of {len(self.recent_episodes)}")
            self._set_image("flag_resolution", '')
            self._set_image("flag_channels", '')
            self._set_image("flag_codec", '')
        except Exception as error:
            log.exception("sentry: channel 4: %s", error)

    # -- channel 1 -----------------------------------------------------------------------------------------

    def update_display(self, player_state):
        try:
            self._clear_property("CurrentChannel")
            if not player_state:
                # standby: standby_channel.png isn't in the add-on, so the number goes ''
                for name in ("flag_channels", "flag_codec", "flag_resolution"):
                    self._set_image(name, '')
                self._set_label("title", '')
                self._set_label("info", '')
                self._set_status_visible(False)
                self._clear_property("IsMusic")
                self._clear_property("IsExtendedAudio")
                standby_background = self.media('STANDBY 3RD SCREEN BG.png')
                if os.path.exists(standby_background):
                    self._set_image("background", standby_background)
                elif os.path.exists(self.media('VIDEO 3RD SCREEN INFO BG.png')):
                    self._set_image("background", self.media('VIDEO 3RD SCREEN INFO BG.png'))
                if os.path.exists(self.media('standby_genre.png')):
                    self._set_image("genre", self.media('standby_genre.png'))
                if os.path.exists(self.media('standby_poster.jpg')):
                    self._set_image("poster", self.media('standby_poster.jpg'))
                self._set_image("album", '')
                self._image_if_exists("number", self.media('standby_channel.png'))
                return
            self._set_status_visible(False)
            is_audio = player_state["player_type"] == "audio"
            if is_audio:
                self._set_image("poster", '')
            else:
                self._set_image("album", '')
            file_path = player_state["item"].get("file", "")
            filename = os.path.basename(file_path)
            is_extended_audio = False
            extended_audio_metadata = None
            found_folder_art = False
            if is_audio and " - " in filename and filename.count(" - ") >= 6:
                parts = os.path.splitext(filename)[0].split(" - ")
                if len(parts) >= 7 and parts[4].isdigit() and parts[6].isdigit():
                    is_extended_audio = True
                    extended_audio_metadata = {
                        'artist': parts[0].strip(), 'title': parts[1].strip(), 'album': parts[2].strip(),
                        'genre': parts[3].strip(), 'year': parts[4].strip(), 'audio_codec': parts[5].strip(),
                        'bitrate': parts[6].strip()}
                    folder_path = os.path.dirname(file_path)
                    for art_file in ["folder.jpg", "album.jpg"]:
                        poster_url = image_url(self.image_base, os.path.join(folder_path, art_file))
                        if not self._exists_remote(poster_url):
                            continue
                        try:
                            local_artwork = self.download_and_cache_image(poster_url, "artwork")
                            if local_artwork:
                                self._set_image("album", local_artwork)
                                found_folder_art = True
                                break
                        except Exception as error:
                            log.error("sentry: album artwork: %s", error)
            if is_audio:
                self._set_property("IsMusic", "true")
                if is_extended_audio:
                    self._set_property("IsExtendedAudio", "true")
                else:
                    self._clear_property("IsExtendedAudio")
            else:
                self._clear_property("IsMusic")
                self._clear_property("IsExtendedAudio")
            background = self.media('MUSIC VIZ 3RD SCREEN BG.png' if is_audio else 'VIDEO 3RD SCREEN INFO BG.png')
            if os.path.exists(background):
                self._set_image("background", background)
            artwork = self.get_artwork_urls(player_state)
            metadata = self.format_metadata(player_state)
            if is_extended_audio and extended_audio_metadata:
                metadata.update(extended_audio_metadata)
            if is_audio:
                self._set_label("title", "")
                self._set_label("info", "")
            else:
                self._set_label("title", metadata.get("title", ""))
                self._set_label("info", metadata["custom_info_text"] if "custom_info_text" in metadata else "")
            if not found_folder_art:
                artwork_url = ''
                # music looks for thumbs, which get_artwork_urls never gives: no picture (fallback_music.jpg
                # isn't in the add-on), and the album art isn't cleared for music: an old one stays
                for art_type in (['thumb', 'album.thumb', 'artist.thumb'] if is_audio
                                 else ['poster', 'tvshow.poster', 'season_poster', 'thumb']):
                    if art_type in artwork:
                        artwork_url = artwork[art_type]
                        break
                self._set_image("poster" if is_audio else "album", '')
                target = "album" if is_audio else "poster"
                fallback = self.media('fallback_music.jpg' if is_audio else 'fallback_tvshow.jpg')
                try:
                    if artwork_url:
                        if artwork_url.startswith("local:"):
                            self._set_image(target, artwork_url[6:])
                        else:
                            local_artwork = self.download_and_cache_image(artwork_url, "artwork")
                            if local_artwork:
                                self._set_image(target, local_artwork)
                            elif os.path.exists(fallback):
                                self._set_image(target, fallback)
                    elif os.path.exists(fallback):
                        self._set_image(target, fallback)
                except Exception as error:
                    log.error("sentry: artwork: %s", error)
            if is_extended_audio:
                self.update_audio_genre_artwork(metadata.get("genre", "Unknown Genre"))
            else:
                self.update_genre_artwork_section(player_state, is_audio)
            if is_audio:
                media_flags = {'audio_codec': metadata.get('audio_codec', ''),
                               'audio_channels': metadata.get('audio_channels', '2'),
                               'bitrate': metadata.get('bitrate', '192'), 'video_resolution': None}
            else:
                media_flags = self.get_media_flags(player_state)
            self.update_media_flags(media_flags)
        except Exception as error:
            log.error("sentry: update_display: %s", error)

    def _exists_remote(self, url):
        """The add-on's HEAD request (5 s): any error = not there."""
        try:
            request = urllib.request.Request(url, method='HEAD')
            if self.auth_header:
                request.add_header("Authorization", self.auth_header)
            _close(self._opener(request, timeout=5))
            return True
        except Exception:
            return False

    def get_artwork_urls(self, player_state):
        item = player_state["item"]
        artwork = {}
        file_path = item.get("file", "")
        if file_path:
            try:
                art_url = image_url(self.image_base, folder_jpg_path(file_path))
                if self._exists_remote(art_url):
                    artwork['poster'] = art_url
            except Exception as error:
                log.error("sentry: folder.jpg: %s", error)
        if 'poster' not in artwork:
            fallback = self.media('fallback_music.jpg' if player_state["player_type"] == "audio"
                                  else 'fallback_tvshow.jpg')
            if os.path.exists(fallback):
                artwork['poster'] = f"local:{fallback}"
        return artwork

    def format_metadata(self, player_state):
        item = player_state["item"]
        metadata = {"title": item.get("title", "Unknown Title")}
        file_path = item.get("file", "")
        if file_path:
            filename = os.path.basename(file_path)
            if filename.count(" - ") >= 2:
                metadata = apply_extended_filename_metadata(player_state, metadata)
                parts = os.path.splitext(filename)[0].split(" - ")
                if len(parts) >= 8 and parts[7].strip() in HOLIDAYS:
                    metadata["holiday"] = parts[7].strip()
                if "custom_info_text" in metadata:
                    return metadata
        if "duration" in item:
            metadata["duration"] = f"{item['duration'] // 60} min"
        return metadata

    def get_media_flags(self, player_state):
        flags = {'audio_codec': None, 'audio_channels': None, 'video_resolution': None}
        try:
            if player_state["player_type"] != "audio":
                file_path = player_state["item"].get("file", "")
                if file_path:
                    filename = os.path.basename(file_path)
                    if " - " in filename:
                        info = parse_extended_filename(filename)
                        if info.get("resolution"):
                            resolution = info["resolution"]
                            flags['video_resolution'] = {"2160": "4k", "4K": "4k"}.get(resolution, resolution)
                        if info.get("audio_channels"):
                            flags['audio_channels'] = info["audio_channels"]
                        if info.get("audio_codec"):
                            flags['audio_codec'] = info["audio_codec"]
                if not flags['video_resolution']:
                    flags['video_resolution'] = "1080"
        except Exception as error:
            log.error("sentry: media flags: %s", error)
        return flags

    def update_media_flags(self, media_flags):
        try:
            for name in ("flag_channels", "flag_codec", "flag_resolution"):
                self._set_image(name, '')
            audio = self.media('flags', 'audio')
            is_audio_content = not media_flags.get('video_resolution') and media_flags.get('audio_codec')
            if is_audio_content:
                if media_flags.get('bitrate'):
                    bitrate = media_flags['bitrate']
                    bitrate_set = False
                    for name in (f"{bitrate}k.png", f"{bitrate}kbps.png", f"bitrate_{bitrate}.png", f"{bitrate}.png"):
                        if os.path.exists(os.path.join(audio, name)):
                            self._set_image("flag_resolution", os.path.join(audio, name))
                            bitrate_set = True
                            break
                    if not bitrate_set:
                        try:
                            bitrate_value = int(bitrate)
                            for common in ["320", "256", "192", "128", "96"]:
                                if bitrate_value >= int(common) and os.path.exists(os.path.join(audio, f"{common}k.png")):
                                    self._set_image("flag_resolution", os.path.join(audio, f"{common}k.png"))
                                    bitrate_set = True
                                    break
                        except ValueError:
                            pass
                    if not bitrate_set and os.path.exists(os.path.join(audio, "192k.png")):
                        self._set_image("flag_resolution", os.path.join(audio, "192k.png"))
                if media_flags.get('audio_channels'):
                    channels = media_flags['audio_channels']
                    channels_path = os.path.join(audio, f"{channels}ch.png")
                    if not os.path.exists(channels_path):
                        channels_path = os.path.join(audio, f"{channels}.png")
                    if os.path.exists(channels_path):
                        self._set_image("flag_channels", channels_path)
                    else:
                        fallback = os.path.join(audio, "2ch.png")
                        if not os.path.exists(fallback):
                            fallback = os.path.join(audio, "2.png")
                        if os.path.exists(fallback):
                            self._set_image("flag_channels", fallback)
                if media_flags.get('audio_codec'):
                    codec = media_flags['audio_codec']
                    codec_path = os.path.join(audio, f"{codec}.png")
                    if not os.path.exists(codec_path):
                        codec_path = os.path.join(audio, f"{codec.lower()}.png")
                    if os.path.exists(codec_path):
                        self._set_image("flag_codec", codec_path)
                    elif codec.upper() == "MP3" and os.path.exists(os.path.join(audio, "mp3.png")):
                        self._set_image("flag_codec", os.path.join(audio, "mp3.png"))
            else:
                if media_flags.get('video_resolution'):
                    resolution = media_flags['video_resolution']
                    resolution_path = self.media('flags', 'res', f"{resolution}.png")
                    if os.path.exists(resolution_path):
                        self._set_image("flag_resolution", resolution_path)
                    else:
                        fallback_map = {"2160": "4k.png", "4k": "4k.png", "4K": "4k.png", "1080": "1080p.png",
                                        "720": "720p.png", "480": "480p.png"}
                        if resolution in fallback_map:
                            fallback = self.media('flags', 'res', fallback_map[resolution])
                            if os.path.exists(fallback):
                                self._set_image("flag_resolution", fallback)
                if media_flags.get('audio_channels'):
                    channels = media_flags['audio_channels']
                    channels_path = os.path.join(audio, f"{channels}ch.png")
                    if not os.path.exists(channels_path):
                        channels_path = os.path.join(audio, f"{channels}.png")
                    if os.path.exists(channels_path):
                        self._set_image("flag_channels", channels_path)
                if media_flags.get('audio_codec'):
                    codec = media_flags['audio_codec']
                    codec_path = os.path.join(audio, f"{codec}.png")
                    if not os.path.exists(codec_path):
                        codec_path = os.path.join(audio, f"{codec.lower()}.png")
                    if os.path.exists(codec_path):
                        self._set_image("flag_codec", codec_path)
        except Exception as error:
            log.error("sentry: update_media_flags: %s", error)

    def update_genre_artwork_section(self, player_state, is_audio):
        """The genre's station picture and channel-number picture, from the file name (movies: the 3rd part,
        TV: the 4th; a holiday as the last part picks the holiday's pictures). What isn't found leaves the old
        picture (no genre at all: both stay; default_genre.png isn't in the add-on)."""
        try:
            genre = holiday = None
            is_movie_format = False
            file_path = player_state["item"].get("file", "")
            if file_path:
                filename = os.path.basename(file_path)
                if " - " in filename:
                    parts = os.path.splitext(filename)[0].split(" - ")
                    if "x" not in parts[0]:          # any "x" in the first part counts as SSxEE (kept)
                        is_movie_format = True
                        if len(parts) >= 3:
                            genre = parts[2].strip()
                        if len(parts) >= 7 and parts[6].strip() in HOLIDAYS:
                            holiday = parts[6].strip()
                    else:
                        if len(parts) >= 4:
                            genre = parts[3].strip()
                        if len(parts) >= 8 and parts[7].strip() in HOLIDAYS:
                            holiday = parts[7].strip()
            default_genre = self.media('default_genre.png')
            if not genre:
                if os.path.exists(default_genre):
                    self._set_image("genre", default_genre)
                return
            folder = "music" if is_audio else "movies" if is_movie_format else "television"
            stations_base = self.media('flags', 'stations', folder)
            numbers_base = self.media('flags', 'numbers', folder)
            if not os.path.exists(stations_base):
                stations_base = self.media('flags', 'stations', "television")
            if not os.path.exists(numbers_base):
                numbers_base = self.media('flags', 'numbers', "television")
            stations_fallback = os.path.join(stations_base, "Bumpers.png")
            numbers_fallback = os.path.join(numbers_base, "Bumpers.png")
            holiday_artwork_used = False
            if holiday:
                holiday_stations = self.media('flags', 'stations', 'holiday', holiday.lower())
                holiday_numbers = self.media('flags', 'numbers', 'holiday', holiday.lower())
                if not os.path.exists(holiday_stations):
                    holiday_stations = self.media('flags', 'stations', 'holiday')
                if not os.path.exists(holiday_numbers):
                    holiday_numbers = self.media('flags', 'numbers', 'holiday')
                holiday_image = self._station(os.path.join(holiday_stations, f"{holiday.lower()}.png"))
                holiday_number = os.path.join(holiday_numbers, f"{holiday.lower()}.png")
                if holiday_image:
                    self._set_image("genre", holiday_image)
                    holiday_artwork_used = True
                if os.path.exists(holiday_number):
                    self._set_image("number", holiday_number)
                    holiday_artwork_used = True
            if holiday_artwork_used:
                return
            variations = genre_variations(genre)
            genre_artwork_path = None
            for variation in variations:
                genre_artwork_path = self._station(os.path.join(stations_base, variation))
                if genre_artwork_path:
                    break
            if not genre_artwork_path:
                genre_artwork_path = self._station(stations_fallback)
            channel_number_path = None
            for variation in variations:
                if os.path.exists(os.path.join(numbers_base, variation)):
                    channel_number_path = os.path.join(numbers_base, variation)
                    break
            if not channel_number_path and os.path.exists(numbers_fallback):
                channel_number_path = numbers_fallback
            if genre_artwork_path:
                self._set_image("genre", genre_artwork_path)
            else:
                self._set_image("genre", default_genre if os.path.exists(default_genre) else '')
            if channel_number_path:
                self._set_image("number", channel_number_path)
        except Exception as error:
            log.error("sentry: genre artwork: %s", error)

    def update_audio_genre_artwork(self, genre):
        """Extended audio files: flags/stations/music and flags/numbers/music, then the first of the "common
        music genres" there (Pop on the add-on's pictures), then Music.png (not there)."""
        try:
            stations_base = self.media('flags', 'stations', 'music')
            numbers_base = self.media('flags', 'numbers', 'music')
            if not os.path.exists(stations_base):
                stations_base = self.media('flags', 'stations', "television")
            if not os.path.exists(numbers_base):
                numbers_base = self.media('flags', 'numbers', "television")
            variations = genre_variations(genre)
            common = ["Pop.png", "Rock.png", "HipHop.png", "RnB.png", "Jazz.png", "Classical.png", "Electronic.png",
                      "Country.png", "Folk.png", "Reggae.png", "Blues.png"]
            genre_artwork_path = None
            for name in variations + common + ["Music.png"]:
                genre_artwork_path = self._station(os.path.join(stations_base, name))
                if genre_artwork_path:
                    break
            channel_number_path = None
            for name in variations + common + ["Music.png"]:
                if os.path.exists(os.path.join(numbers_base, name)):
                    channel_number_path = os.path.join(numbers_base, name)
                    break
            if genre_artwork_path:
                self._set_image("genre", genre_artwork_path)
            else:
                default_genre = self.media('default_genre.png')
                self._set_image("genre", default_genre if os.path.exists(default_genre) else '')
            if channel_number_path:
                self._set_image("number", channel_number_path)
        except Exception as error:
            log.error("sentry: audio genre artwork: %s", error)

    # -- files ---------------------------------------------------------------------------------------------

    def save_state(self):
        try:
            if self.previous_player_state:
                state = {'player_id': self.previous_player_state.get('player_id'),
                         'player_type': self.previous_player_state.get('player_type'),
                         'item_id': self.previous_item_id}
                with open(self.state_file, 'w') as handle:
                    json.dump(state, handle)
        except Exception as error:
            log.error("sentry: saving state: %s", error)

    def restore_state(self):
        try:
            if os.path.exists(self.state_file):
                with open(self.state_file) as handle:
                    state = json.load(handle)
                self.previous_item_id = state.get('item_id')
                return True
        except Exception as error:
            log.error("sentry: restoring state: %s", error)
        return False

    def download_and_cache_image(self, url, image_type):
        """<cache>/<type>_<md5 of the address>.jpg, downloaded once (a file there is used as it is): three tries,
        15 s each, 2 and 4 s apart. None if it couldn't be had."""
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            local_path = os.path.join(self.cache_dir, f"{image_type}_{hashlib.md5(url.encode()).hexdigest()}.jpg")
            if os.path.exists(local_path):
                return local_path
            if url.startswith('nfs://'):
                image = f"image://{urllib.parse.quote(url, safe='')}/"
                url = f"http://{self.ip}:{self.port}/image/{urllib.parse.quote(image, safe='')}"
            headers = {"Authorization": self.auth_header} if self.auth_header else {}
            request = urllib.request.Request(url, headers=headers)
            for retry in range(3):
                try:
                    response = self._opener(request, timeout=15)
                    try:
                        image_data = response.read()
                    finally:
                        _close(response)
                    with open(local_path, 'wb') as handle:
                        handle.write(image_data)
                    return local_path
                except (urllib.error.URLError, socket.timeout) as error:
                    log.error("sentry: downloading %s (attempt %d): %s", url, retry + 1, error)
                    if retry < 2:
                        if self._sleep((retry + 1) * 2):
                            return None
                    else:
                        return None
            return None
        except Exception as error:
            log.error("sentry: downloading %s: %s", url, error)
            return None

    def cleanup_cache(self):
        """More than 100 files: the oldest go. Over 50 MB (counted over the files listed before): the largest
        go until it's under."""
        try:
            if not os.path.exists(self.cache_dir):
                return
            files = [os.path.join(self.cache_dir, f) for f in os.listdir(self.cache_dir)
                     if os.path.isfile(os.path.join(self.cache_dir, f))]
            if len(files) > MAX_CACHE_FILES:
                files.sort(key=os.path.getmtime)
                for path in files[:len(files) - MAX_CACHE_FILES]:
                    try:
                        os.remove(path)
                    except OSError as error:
                        log.warning("sentry: removing %s: %s", path, error)
            total_size_mb = sum(os.path.getsize(f) for f in files if os.path.exists(f)) / (1024 * 1024)
            if total_size_mb > MAX_CACHE_SIZE_MB:
                files = [f for f in files if os.path.exists(f)]
                files.sort(key=os.path.getsize, reverse=True)
                current_size_mb = total_size_mb
                for path in files:
                    if current_size_mb <= MAX_CACHE_SIZE_MB:
                        break
                    if os.path.exists(path):
                        size_mb = os.path.getsize(path) / (1024 * 1024)
                        try:
                            os.remove(path)
                            current_size_mb -= size_mb
                        except OSError as error:
                            log.warning("sentry: removing %s: %s", path, error)
        except Exception as error:
            log.warning("sentry: cleaning the cache: %s", error)


def _close(response):
    close = getattr(response, "close", None)
    if close:
        try:
            close()
        except Exception:
            pass
