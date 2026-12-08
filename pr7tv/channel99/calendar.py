"""Page 1, the calendar: "AIRING TODAY" and "THIS WEEK" from Sonarr and Radarr (Overlay.fetchSonarrCalendar,
fetchRadarrCalendar, _updateCalendarData, updateTodayDisplay, rotateTodayItem).

Sonarr's calendar for a week and each series' details, Radarr's for 30 days (the settings SonarrEnabled /
SonarrURL / SonarrAPIKey and the Radarr ones, X-Api-Key). Posters and "in the library" from PR7-TV's library
(Paragon TV asked Kodi's: a show by its title, a movie by title and year), its poster.jpg and the like in the
show's or movie's folder, else Sonarr's / Radarr's picture on the internet.

Fixed (the owner, 2026-12-08): Paragon TV took a movie's physical release date first, so a film released in
cinemas this week but on disc months ago came back dated in the past and was listed in "This Week" under a
weekday name. PR7-TV takes the first of physical / digital / cinemas that's today or later, and leaves a
movie out when all of them have passed.
"""

import datetime as _dt
import calendar as _calendar
import json
import logging
import os
import re
import time as _time
import urllib.request

from ..engine.library import EPISODES, MOVIES

log = logging.getLogger("pr7tv.channel99.calendar")

YEAR = re.compile(r"[\(\[]?(19\d{2}|20\d{2})[\)\]]?")
ART_ORDER = ("poster", "fanart", "landscape", "banner")
WEEK_SLOTS = 10


def _get(url, key, timeout):
    request = urllib.request.Request(url)
    request.add_header("X-Api-Key", key)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def day_text(day, today, far_format):
    days = (day - today).days
    if days == 0:
        return "Today"
    if days == 1:
        return "Tomorrow"
    if days <= 7:
        return day.strftime("%A")
    return day.strftime(far_format)


class LibraryArt:
    """The library's shows and movies by title, with their folders' pictures (Paragon TV's memo per refresh)."""

    def __init__(self, items, local_path):
        self.shows, self.movies = {}, {}
        for item in items:
            if item.kind == EPISODES and item.showtitle:
                self.shows.setdefault(item.showtitle.lower(), item.file)
            elif item.kind == MOVIES and item.title:
                match = YEAR.search(os.path.basename(item.file))
                self.movies.setdefault(item.title.lower(), []).append((match.group(1) if match else "", item.file))
        self.local_path = local_path
        self._memo = {}

    @staticmethod
    def _pictures(folder, stem=None):
        for art in ART_ORDER:
            names = [art + ".jpg", art + ".png"]
            if stem:
                names += ["%s-%s.jpg" % (stem, art), "%s-%s.png" % (stem, art)]
            if art == "poster":
                names += ["folder.jpg", "folder.png"]
            for name in names:
                path = os.path.join(folder, name)
                if os.path.exists(path):
                    return path
        return ""

    def show(self, title):
        """(in the library, its picture or "")."""
        key = ("show", (title or "").lower())
        if key not in self._memo:
            recorded = self.shows.get(key[1])
            found = (False, "")
            if recorded:
                local = self.local_path(recorded)
                picture = ""
                if local:
                    folder = os.path.dirname(local)
                    for show in (folder, os.path.dirname(folder)):
                        if os.path.exists(os.path.join(show, "tvshow.nfo")):
                            break
                    else:
                        show = os.path.dirname(folder) if "season" in os.path.basename(folder).lower() else folder
                    picture = self._pictures(show)
                found = (True, picture)
            self._memo[key] = found
        return self._memo[key]

    def movie(self, title, year):
        key = ("movie", (title or "").lower(), str(year or ""))
        if key not in self._memo:
            found = (False, "")
            for file_year, recorded in self.movies.get(key[1], []):
                if file_year and key[2] and file_year != key[2]:
                    continue
                local = self.local_path(recorded)
                picture = ""
                if local:
                    picture = self._pictures(os.path.dirname(local), os.path.splitext(os.path.basename(local))[0])
                found = (True, picture)
                break
            self._memo[key] = found
        return self._memo[key]


def _remote_picture(images, kinds):
    for kind in kinds:
        for image in images or []:
            if image.get("coverType") == kind and image.get("remoteUrl"):
                return image["remoteUrl"]
    return ""


def sonarr(url, key, today, art, get=_get):
    """fetchSonarrCalendar: the week's episodes as dicts."""
    base = url.rstrip("/")
    end = today + _dt.timedelta(days=7)
    try:
        calendar = get("%s/api/v3/calendar?start=%s&end=%s" % (base, today.strftime("%Y-%m-%d"),
                                                               end.strftime("%Y-%m-%d")), key, 10)
    except Exception as error:                     # noqa: BLE001 - as Paragon TV: nothing from Sonarr
        log.warning("Sonarr's calendar: %s", error)
        return []
    series = {}
    for series_id in sorted({item.get("seriesId") for item in calendar if item.get("seriesId")}):
        try:
            series[series_id] = get("%s/api/v3/series/%d" % (base, series_id), key, 5)
        except Exception as error:                 # noqa: BLE001
            log.warning("Sonarr's series %s: %s", series_id, error)
    episodes = []
    for item in calendar:
        try:
            air_time, day = "", None
            stamp = item.get("airDateUtc", "")
            if stamp:
                try:
                    utc = _dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
                    local = _time.localtime(_calendar.timegm(utc.timetuple()))
                    when = _dt.datetime(local.tm_year, local.tm_mon, local.tm_mday, local.tm_hour, local.tm_min)
                    air_time = when.strftime("%I:%M %p").lstrip("0")
                    day = when.date()
                except ValueError:
                    day = None
            if day is None:
                text = item.get("airDate", "")
                if not text:
                    continue
                try:
                    year, month, date = (int(part) for part in text.split("-")[:3])
                    day = _dt.date(year, month, date)
                except ValueError:
                    continue
            days = (day - today).days
            today_ = days == 0
            day_str = day_text(day, today, "%m/%d")
            info = series.get(item.get("seriesId"), {})
            title = info.get("title", "Unknown Show")
            has_file = bool(item.get("hasFile", False))
            if has_file:
                status = "Downloaded"
            elif today_:
                status = "Airing at %s" % air_time if air_time else "Airing Today"
            else:
                status = "%s at %s" % (day_str, air_time) if air_time else day_str
            in_library, poster = art.show(title)
            poster = poster or _remote_picture(info.get("images"), ("poster", "fanart"))
            episodes.append({"type": "tv", "seriesTitle": title, "season": item.get("seasonNumber", 0),
                             "episode": item.get("episodeNumber", 0), "title": item.get("title", ""),
                             "date": day, "airTime": air_time, "isToday": today_, "daysUntil": days,
                             "dayStr": day_str, "status": status, "hasFile": has_file, "poster": poster,
                             "inLibrary": in_library})
        except Exception as error:                 # noqa: BLE001 - one bad episode: on to the next
            log.warning("Sonarr's episode: %s", error)
    return episodes


def release_date(item, today):
    """The movie's release to show: the first of physical / digital / cinemas that's today or later (the fix);
    None when all have passed."""
    for name in ("physicalRelease", "digitalRelease", "inCinemas"):
        text = item.get(name) or ""
        if not text:
            continue
        try:
            day = _dt.datetime.strptime(text.split("T")[0], "%Y-%m-%d").date()
        except ValueError:
            continue
        if day >= today:
            return day
    return None


def radarr(url, key, today, art, get=_get):
    """fetchRadarrCalendar: the month's films as dicts."""
    base = url.rstrip("/")
    end = today + _dt.timedelta(days=30)
    try:
        calendar = get("%s/api/v3/calendar?start=%s&end=%s" % (base, today.strftime("%Y-%m-%d"),
                                                               end.strftime("%Y-%m-%d")), key, 10)
    except Exception as error:                     # noqa: BLE001
        log.warning("Radarr's calendar: %s", error)
        return []
    movies = []
    for item in calendar:
        try:
            day = release_date(item, today)
            if day is None:
                continue
            days = (day - today).days
            day_str = day_text(day, today, "%m/%d/%Y")
            title, year = item.get("title", "Unknown Movie"), item.get("year", "")
            has_file = bool(item.get("hasFile", False))
            status = "Available" if has_file else "Releasing Today" if days == 0 else "Releases %s" % day_str
            in_library, poster = art.movie(title, year)
            poster = poster or _remote_picture(item.get("images"), ("poster",))
            movies.append({"type": "movie", "title": title, "year": year, "date": day, "isToday": days == 0,
                           "daysUntil": days, "dayStr": day_str, "status": status, "hasFile": has_file,
                           "poster": poster, "inLibrary": in_library})
        except Exception as error:                 # noqa: BLE001
            log.warning("Radarr's movie: %s", error)
    return movies


class Calendar:
    """The page's fetch, properties and rotation."""

    gate = "PTV.Calendar"
    seconds = 25
    rotate_first, rotate_every = 10.0, 5.0

    def __init__(self, setting, library_items, local_path, get=_get, today=lambda: _dt.date.today()):
        self.setting = setting
        self.library_items = library_items
        self.local_path = local_path
        self.get = get
        self.today = today

    def configured(self):
        return self.setting("SonarrEnabled") == "true" or self.setting("RadarrEnabled") == "true"

    def fetch(self):
        today = self.today()
        art = LibraryArt(self.library_items(), self.local_path)
        found = []
        if self.setting("SonarrEnabled") == "true" and self.setting("SonarrURL") and self.setting("SonarrAPIKey"):
            found += sonarr(self.setting("SonarrURL"), self.setting("SonarrAPIKey"), today, art, self.get)
        if self.setting("RadarrEnabled") == "true" and self.setting("RadarrURL") and self.setting("RadarrAPIKey"):
            found += radarr(self.setting("RadarrURL"), self.setting("RadarrAPIKey"), today, art, self.get)
        found.sort(key=lambda item: item["date"])          # stable: Sonarr's before Radarr's on a day
        return found

    @staticmethod
    def today_items(data):
        return [item for item in data if item["isToday"]]

    @staticmethod
    def today_props(item):
        if item["type"] == "tv":
            return {"PTV.Calendar.Today.Title": item["seriesTitle"],
                    "PTV.Calendar.Today.Episode": "%s (S%02dE%02d)" % (item["title"], item["season"],
                                                                      item["episode"]),
                    "PTV.Calendar.Today.Status": item["status"], "PTV.Calendar.Today.Poster": item["poster"]}
        return {"PTV.Calendar.Today.Title": item["title"], "PTV.Calendar.Today.Episode": "(%s)" % item["year"],
                "PTV.Calendar.Today.Status": item["status"], "PTV.Calendar.Today.Poster": item["poster"]}

    NOTHING = {"PTV.Calendar.Today.Title": "No new releases today",
               "PTV.Calendar.Today.Episode": "Check back tomorrow!",
               "PTV.Calendar.Today.Status": "", "PTV.Calendar.Today.Poster": ""}

    def props(self, data):
        if not data:
            return dict(self.NOTHING)             # (the week's lines are left as they were, as Paragon TV)
        today = self.today_items(data)
        out = self.today_props(today[0]) if today else dict(self.NOTHING)
        week = [item for item in data if not item["isToday"] and item["daysUntil"] <= 7]
        for i in range(WEEK_SLOTS):
            if i < len(week):
                item = week[i]
                if item["type"] == "tv":
                    label = "%s S%02dE%02d - %s" % (item["seriesTitle"], item["season"], item["episode"],
                                                    item["dayStr"])
                else:
                    label = "%s (%s) - %s" % (item["title"], item["year"], item["dayStr"])
                out["PTV.Calendar.Week.%d" % (i + 1)] = label
                out["PTV.Calendar.Week.%d.InLibrary" % (i + 1)] = "true" if item["inLibrary"] else "false"
            else:
                out["PTV.Calendar.Week.%d" % (i + 1)] = ""
                out["PTV.Calendar.Week.%d.InLibrary" % (i + 1)] = "false"
        return out

    def rotate(self, data, index):
        """rotateTodayItem: the next of today's; (props, index)."""
        today = self.today_items(data or [])
        if not today:
            return {}, index
        index = (index + 1) % len(today)
        return self.today_props(today[index]), index
