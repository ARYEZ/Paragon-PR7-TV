"""The weather across every channel 99 page (Overlay.updateWeatherInfo / _updateHourlyStrip / _applySunsetIcon).

Paragon TV read Kodi's weather add-on; PR7-TV asks Open-Meteo (no key) for the place in the WeatherZip setting
(a US ZIP code, looked up once with Open-Meteo's geocoding and kept, or "latitude,longitude"). Its WMO weather
codes become Kodi's condition codes, the names of Paragon TV's pictures in resources/weather, day or night as
Kodi's add-ons give them. The forecast is asked for at most every half hour (Kodi's add-ons refresh on their
own clock too); the properties are worked out from it each time a page shows, as Paragon TV did.

Properties (Paragon TV's): PTV.Weather.Temperature ("84°F"), .Conditions, .Location, .CurrentIcon ("32.png",
or "32-sunset.png" near sunset), and for the five columns of the hourly strip PTV.Weather.Hour{0..4}.Time
("2pm"), .Icon, .Temp, .Condition. The strip's columns sit on the fixed marks 2, 5, 8 and 11 (morning and
evening) from the next one on; each takes the forecast hour nearest its mark, if within 90 minutes.
"""

import datetime as _dt
import json
import logging
import os
import re
import urllib.parse
import urllib.request

log = logging.getLogger("pr7tv.channel99.weather")

FORECAST = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
            "&current=temperature_2m,weather_code,is_day&hourly=temperature_2m,weather_code,is_day"
            "&daily=sunset&temperature_unit=fahrenheit&timezone=auto&forecast_days=3")
GEOCODE = "https://geocoding-api.open-meteo.com/v1/search?name=%s&count=1&language=en&format=json&countryCode=US"
TIMEOUT = 10
REFRESH_SECONDS = 1800
STATE_FILE = "channel99_weather.json"

# WMO code -> (Kodi condition code by day, by night, the conditions' words). Kodi's codes are Yahoo's
# (resources/weather/README.txt); a code with no picture there draws nothing, as in Kodi.
CONDITIONS = {
    0: (32, 31, "Clear"),
    1: (34, 33, "Mostly Clear"),
    2: (30, 29, "Partly Cloudy"),
    3: (26, 26, "Cloudy"),
    45: (20, 20, "Fog"),
    48: (20, 20, "Fog"),
    51: (9, 9, "Light Drizzle"),
    53: (9, 9, "Drizzle"),
    55: (9, 9, "Heavy Drizzle"),
    56: (8, 8, "Freezing Drizzle"),
    57: (8, 8, "Freezing Drizzle"),
    61: (11, 11, "Light Rain"),
    63: (12, 12, "Rain"),
    65: (12, 12, "Heavy Rain"),
    66: (10, 10, "Freezing Rain"),
    67: (10, 10, "Freezing Rain"),
    71: (14, 14, "Light Snow"),
    73: (16, 16, "Snow"),
    75: (41, 41, "Heavy Snow"),
    77: (13, 13, "Snow Grains"),
    80: (11, 11, "Light Showers"),
    81: (12, 12, "Showers"),
    82: (12, 12, "Heavy Showers"),
    85: (14, 14, "Snow Showers"),
    86: (46, 46, "Heavy Snow Showers"),
    95: (4, 4, "Thunderstorms"),
    96: (3, 3, "Thunderstorms with Hail"),
    99: (3, 3, "Thunderstorms with Hail"),
}
SUNSET_VARIANTS = {"28.png": "28-sunset.png", "30.png": "30-sunset.png", "32.png": "32-sunset.png",
                   "34.png": "34-sunset.png", "36.png": "36-sunset.png", "44.png": "44-sunset.png"}


def kodi_code(wmo, is_day):
    day, night, words = CONDITIONS.get(int(wmo), (26, 26, "Cloudy"))
    return (day if is_day else night), words


def temperature(value):
    """Kodi's Weather.Temperature: "84°F"."""
    return u"%d°F" % int(round(float(value)))


def hour_label(when):
    """A column's label: "2pm", "11pm", "2am"."""
    return when.strftime("%I%p").lstrip("0").lower()


def _parse(stamp):
    return _dt.datetime.strptime(stamp[:16], "%Y-%m-%dT%H:%M")


def _get(url, opener=urllib.request.urlopen):
    with opener(url, timeout=TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))


def coordinates(place, data_dir, get=_get):
    """(latitude, longitude, name) for the setting: "latitude,longitude" as given, a ZIP code looked up once
    (kept in channel99_weather.json). None when there's nothing to go on."""
    place = (place or "").strip()
    if not place:
        return None
    match = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*", place)
    if match:
        return float(match.group(1)), float(match.group(2)), ""
    state = _load(data_dir)
    known = state.get("places", {}).get(place)
    if known:
        return known[0], known[1], known[2]
    found = get(GEOCODE % urllib.parse.quote(place)).get("results") or []
    if not found:
        log.warning("weather: no place found for %r", place)
        return None
    best = found[0]
    result = (float(best["latitude"]), float(best["longitude"]), best.get("name", ""))
    state.setdefault("places", {})[place] = list(result)
    _save(data_dir, state)
    return result


def _load(data_dir):
    try:
        with open(os.path.join(data_dir, STATE_FILE), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data_dir, state):
    path = os.path.join(data_dir, STATE_FILE)
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(state, handle)
        os.replace(path + ".tmp", path)
    except OSError as error:
        log.warning("weather: couldn't keep %s: %s", path, error)


def master_setting(config, name, settings_path, check_output=None):
    """A satellite with no place of its own takes the master's (its settings.xml over SSH, 5 s), else ""."""
    import subprocess
    master = config.get("SatelliteMasterIP") if config.get("SatelliteMode") == "true" else ""
    if not master:
        return ""
    try:
        output = (check_output or subprocess.check_output)(
            ["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", "root@%s" % master, "cat %s" % settings_path],
            stderr=subprocess.DEVNULL, timeout=20)
    except (subprocess.SubprocessError, OSError) as error:
        log.warning("weather: couldn't read the master's %s: %s", name, error)
        return ""
    if isinstance(output, bytes):
        output = output.decode("utf-8", "ignore")
    match = re.search(r'<setting id="%s"[^>]*?(?:value="([^"]*)"|>([^<]*)<)' % re.escape(name), output)
    return ((match.group(1) or match.group(2) or "") if match else "").strip()


class Weather:
    """The forecast, kept for REFRESH_SECONDS, and the properties from it."""

    def __init__(self, data_dir, setting, icons_dir, sunset_icons=lambda: True, sunset_minutes=lambda: 90,
                 get=_get):
        """setting() -> the WeatherZip value; icons_dir: Paragon TV's resources/weather pictures (a sunset one is
        only used when it's there; PR7-TV ships them as .jpg)."""
        self.data_dir = data_dir
        self.setting = setting
        self.icons_dir = icons_dir
        self.sunset_icons = sunset_icons
        self.sunset_minutes = sunset_minutes
        self.get = get
        self.forecast = None
        self.fetched_at = None

    def refresh(self, now):
        """Ask Open-Meteo again when the forecast is half an hour old (or there's none). Errors are logged and
        the last forecast kept."""
        if self.forecast is not None and self.fetched_at is not None and now - self.fetched_at < REFRESH_SECONDS:
            return
        try:
            place = coordinates(self.setting(), self.data_dir, get=self.get)
            if place is None:
                return
            latitude, longitude, name = place
            data = self.get(FORECAST % (latitude, longitude))
            data["_location"] = name
            self.forecast = data
            self.fetched_at = now
        except Exception as error:                 # noqa: BLE001 - no weather: the last one stays
            log.warning("weather: couldn't fetch the forecast: %s", error)

    # -- sunset ---------------------------------------------------------------------------

    def _sunset(self, when):
        for stamp in (self.forecast or {}).get("daily", {}).get("sunset", []) or []:
            try:
                sunset = _parse(stamp)
            except ValueError:
                continue
            if sunset.date() == when.date():
                return sunset
        return None

    def in_sunset_window(self, when):
        """_inSunsetWindow: within SunsetWindowMinutes (90) of the day's sunset (18:00 if unknown)."""
        if not self.sunset_icons():
            return False
        try:
            minutes = int(self.sunset_minutes() or 90)
        except (TypeError, ValueError):
            minutes = 90
        if minutes <= 0:
            minutes = 90
        sunset = self._sunset(when)
        if sunset is None:
            sunset = when.replace(hour=18, minute=0, second=0, microsecond=0)
        else:
            sunset = when.replace(hour=sunset.hour, minute=sunset.minute, second=0, microsecond=0)
        return abs((when - sunset).total_seconds()) <= minutes * 60

    def sunset_icon(self, name, when):
        """_applySunsetIcon: a clear / fair day picture's "-sunset" one near sunset, if it's there."""
        variant = SUNSET_VARIANTS.get(name)
        if not variant or not self.in_sunset_window(when):
            return name
        there = any(os.path.exists(os.path.join(self.icons_dir, file)) for file in (variant, variant[:-4] + ".jpg"))
        return variant if there else name

    # -- the properties ---------------------------------------------------------------------

    def props(self, now):
        """updateWeatherInfo's properties for local time `now` (a datetime); {} with no forecast yet."""
        data = self.forecast
        if not data:
            return {}
        out = {}
        current = data.get("current") or {}
        if "temperature_2m" in current:
            code, words = kodi_code(current.get("weather_code", 3), current.get("is_day", 1))
            out["PTV.Weather.Location"] = data.get("_location", "")
            out["PTV.Weather.Temperature"] = temperature(current["temperature_2m"])
            out["PTV.Weather.Conditions"] = words
            out["PTV.Weather.CurrentIcon"] = self.sunset_icon("%d.png" % code, now)
        out.update(self.hourly(now))
        return out

    def _hours(self):
        hourly = (self.forecast or {}).get("hourly") or {}
        times = hourly.get("time") or []
        temps = hourly.get("temperature_2m") or []
        codes = hourly.get("weather_code") or []
        days = hourly.get("is_day") or []
        found = []
        for index, stamp in enumerate(times):
            try:
                when = _parse(stamp)
                found.append((when, temps[index], codes[index], days[index] if index < len(days) else 1))
            except (ValueError, IndexError, TypeError):
                continue
        return found

    def hourly(self, now):
        """_updateHourlyStrip: five columns on the fixed 3-hour marks from the next one on."""
        start = now.replace(minute=0, second=0, microsecond=0)
        if now.minute != 0:
            start += _dt.timedelta(hours=1)
        while start.hour % 3 != 2:
            start += _dt.timedelta(hours=1)
        targets = [start + _dt.timedelta(hours=3 * i) for i in range(5)]
        # the add-on's forecast starts about now: hours well before it aren't offered
        entries = [entry for entry in self._hours() if entry[0] >= now - _dt.timedelta(minutes=90)]
        out = {}
        for i, target in enumerate(targets):
            out["PTV.Weather.Hour%d.Time" % i] = hour_label(target)
            best, best_diff = None, None
            for entry in entries:
                diff = abs((entry[0] - target).total_seconds())
                if best_diff is None or diff < best_diff:
                    best, best_diff = entry, diff
            if best is not None and best_diff <= 90 * 60 and best[1] is not None:
                code, words = kodi_code(best[2] if best[2] is not None else 3, best[3])
                out["PTV.Weather.Hour%d.Icon" % i] = self.sunset_icon("%d.png" % code, target)
                out["PTV.Weather.Hour%d.Temp" % i] = temperature(best[1])
                out["PTV.Weather.Hour%d.Condition" % i] = words
            else:
                out["PTV.Weather.Hour%d.Icon" % i] = ""
                out["PTV.Weather.Hour%d.Temp" % i] = ""
                out["PTV.Weather.Hour%d.Condition" % i] = ""
        return out
