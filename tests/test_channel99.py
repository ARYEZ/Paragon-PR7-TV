"""Channel 99's pages (pr7tv/channel99): the turn of the pages, the weather, each page's values, the fixes."""

import datetime as dt
import json
import os
import subprocess
import time

import pytest

from pr7tv.channel99 import boxstats, calendar, hub, knowledge, library, recent, server, spotlight, weather
from pr7tv.engine.channel import Channel
from pr7tv.engine.library import EPISODES, MOVIES, SONGS, LibraryItem
from pr7tv.engine.playlist import Playlist, PlaylistItem


class Clock:
    def __init__(self, now=1_800_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def at_once(work, done):
    done(work())


class StandInPage:
    def __init__(self, gate, seconds, values=None, rotate=None, fails=False, configured=True):
        self.gate, self.seconds = gate, seconds
        self.values = values or {}
        self.fetches = 0
        self.fails = fails
        self._configured = configured
        if rotate:
            self.rotate_first, self.rotate_every = rotate

    def configured(self):
        return self._configured

    def fetch(self):
        self.fetches += 1
        if self.fails:
            raise RuntimeError("no")
        return self.fetches

    def props(self, data):
        return dict(self.values, **{"PTV.Test.%s" % self.gate: str(data)})

    def rotate(self, data, index):
        return {"PTV.Calendar.Today.Title": "item %d" % (index + 1)}, index + 1


def stand_in_pages(**changes):
    pages = {
        "calendar": StandInPage("PTV.Calendar", 25, {"PTV.Calendar.Today.Title": "item 0"}, rotate=(10.0, 5.0)),
        "recentlyadded": StandInPage("PTV.RecentlyAdded", 25),
        "recommendations": StandInPage("PTV.Recommendations", 300),
        "serverstats": StandInPage("PTV.ServerStats", 25),
        "mysqlstats": StandInPage("PTV.MySQLStats", 25),
        "kodiboxstats": StandInPage("PTV.KodiBoxStats", 25),
        "knowledge": StandInPage("PTV.ShowWikipedia", 120),
    }
    pages["kodiboxstats"].blank = lambda: {"PTV.KodiBoxStats.Name": ""}
    pages["knowledge"].blank = lambda: {"PTV.Wikipedia.Title": ""}
    pages.update(changes)
    return pages


class StandInWeather:
    def __init__(self):
        self.refreshed = 0

    def refresh(self, now):
        self.refreshed += 1

    def props(self, now):
        return {"PTV.Weather.Temperature": "84°F"}


def make_hub(tmp_path, clock, **changes):
    notes = []
    the_hub = hub.Hub(stand_in_pages(**changes), StandInWeather(), str(tmp_path), clock=clock,
                      notify=lambda message, seconds=3.0: notes.append(message), run=at_once)
    the_hub.notes = notes
    return the_hub


def run_until(the_hub, clock, page, limit=1000, tunes=1, step=0.1):
    while the_hub.showing() != page:
        assert clock.now < 1_800_000_000.0 + limit, "%s never came up" % page
        the_hub.follow(99, tunes)
        the_hub.tick()
        clock.now += step


def run_for(the_hub, clock, seconds, channel=99, tunes=1, step=0.1):
    end = clock.now + seconds
    while clock.now < end - 1e-9:
        the_hub.follow(channel, tunes)
        the_hub.tick()
        clock.now += step
    the_hub.follow(channel, tunes)
    the_hub.tick()


# -- the turn of the pages ------------------------------------------------------------------------

def test_the_pages_turn_in_paragon_tvs_order_and_times(tmp_path):
    clock = Clock()
    the_hub = make_hub(tmp_path, clock)
    seen = []
    last = None
    for _ in range(int(560 / 0.1)):
        the_hub.follow(99, 1)
        the_hub.tick()
        now = the_hub.showing()
        if now != last:
            seen.append((round(clock.now - 1_800_000_000.0, 1), now))
            last = now
        clock.now += 0.1
    pages = [name for _, name in seen if name]
    assert pages == list(hub.ORDER) + ["calendar"]
    starts = {}
    for when, name in seen:
        if name:
            starts.setdefault(name, when)
    assert starts["calendar"] == pytest.approx(0.5, abs=0.15)                        # half a second's settle
    assert starts["recentlyadded"] - starts["calendar"] == pytest.approx(25.3, abs=0.25)  # 25 s + 0.3 s (+ a redraw)
    assert starts["serverstats"] - starts["recommendations"] == pytest.approx(300.3, abs=0.25)
    # between pages nothing is up (LOADING BG shows)
    assert (None in [name for _, name in seen[1:]])


def test_the_weather_goes_up_with_the_first_four_pages_and_stays_for_the_rest(tmp_path):
    clock = Clock()
    the_hub = make_hub(tmp_path, clock)
    weather_on = {}
    for _ in range(int(560 / 0.1)):
        the_hub.follow(99, 1)
        the_hub.tick()
        page = the_hub.showing()
        if page:
            weather_on.setdefault(page, set()).add(the_hub.get("PTV.Weather"))
        clock.now += 0.1
    assert all(states == {"true"} for states in weather_on.values()), weather_on
    assert the_hub.weather.refreshed == 5          # calendar, recently added, spotlight, server, calendar again
    assert the_hub.get("PTV.Weather.Temperature") == "84°F"


def test_library_box_and_knowledge_go_up_only_with_their_values(tmp_path):
    clock = Clock()
    held = []
    the_hub = make_hub(tmp_path, clock)
    the_hub.run = lambda work, done: (held.append((work, done)) if the_hub.fetching in ("calendar", "mysqlstats")
                                      else done(work()))
    run_for(the_hub, clock, 0.6)
    assert the_hub.get("PTV.Calendar") == "true"            # up before its fetch is back, with the last values
    assert the_hub.get("PTV.Weather") == "true"
    work, done = held.pop()
    done(work())
    run_until(the_hub, clock, "serverstats")
    while the_hub.fetching != "mysqlstats":
        run_for(the_hub, clock, 0.2)
    run_for(the_hub, clock, 5)
    assert the_hub.showing() is None                         # LOADING BG while it fetches
    work, done = held.pop()
    done(work())
    run_for(the_hub, clock, 0.2)
    assert the_hub.showing() == "mysqlstats"
    assert the_hub.get("PTV.Weather") == "true"              # still up from the server page


def test_the_calendar_turns_its_items_after_10_seconds_then_every_5(tmp_path):
    clock = Clock()
    the_hub = make_hub(tmp_path, clock)
    titles = []
    for _ in range(int(25 / 0.1)):
        the_hub.follow(99, 1)
        the_hub.tick()
        title = the_hub.get("PTV.Calendar.Today.Title")
        if not titles or titles[-1][1] != title:
            titles.append((round(clock.now - 1_800_000_000.0, 1), title))
        clock.now += 0.1
    assert [t for _, t in titles] == ["", "item 0", "item 1", "item 2", "item 3"]
    assert titles[2][0] - titles[1][0] == pytest.approx(10.0, abs=0.15)
    assert titles[3][0] - titles[2][0] == pytest.approx(5.0, abs=0.15)


def test_leaving_99_takes_everything_down_the_weather_too(tmp_path):
    """The fix: Paragon TV left PTV.Weather up after the library, box and knowledge pages."""
    clock = Clock()
    the_hub = make_hub(tmp_path, clock)
    run_until(the_hub, clock, "kodiboxstats")
    assert the_hub.get("PTV.Weather") == "true"
    run_for(the_hub, clock, 0.2, channel=12)
    assert the_hub.showing() is None
    assert the_hub.get("PTV.Weather") == "false"
    assert the_hub.get("PTV.KodiBoxStats.Name") == ""          # the box page blanks itself, as Paragon TV's
    assert not the_hub.active
    run_for(the_hub, clock, 60, channel=12)
    assert the_hub.showing() is None                            # nothing comes back on another channel


def test_tuning_99_again_takes_the_page_down_and_starts_over(tmp_path):
    """The fix: Paragon TV restarted from the calendar with the page that was up left drawn."""
    clock = Clock()
    the_hub = make_hub(tmp_path, clock)
    run_until(the_hub, clock, "recommendations")
    run_for(the_hub, clock, 0.2, tunes=2)
    assert the_hub.get("PTV.Recommendations") == "false"
    run_for(the_hub, clock, 0.6, tunes=2)
    assert the_hub.showing() == "calendar"
    assert [name for name in hub.ORDER if the_hub.get(the_hub.pages[name].gate) == "true"] == ["calendar"]


def test_tuning_99_again_on_the_calendar_leaves_it_be(tmp_path):
    clock = Clock()
    the_hub = make_hub(tmp_path, clock)
    run_for(the_hub, clock, 5)
    fetched = the_hub.pages["calendar"].fetches
    run_for(the_hub, clock, 5, tunes=2)
    assert the_hub.pages["calendar"].fetches == fetched and the_hub.showing() == "calendar"


def test_no_sonarr_or_radarr_shows_paragon_tvs_notice_and_nothing(tmp_path):
    clock = Clock()
    the_hub = make_hub(tmp_path, clock, calendar=StandInPage("PTV.Calendar", 25, configured=False))
    run_for(the_hub, clock, 10)
    assert the_hub.notes == ["Sonarr/Radarr not configured"]
    assert the_hub.showing() is None and the_hub.get("PTV.Weather") != "true"
    run_for(the_hub, clock, 16)
    assert the_hub.showing() == "recentlyadded"


def test_a_calendar_that_fails_says_so(tmp_path):
    clock = Clock()
    the_hub = make_hub(tmp_path, clock, calendar=StandInPage("PTV.Calendar", 25, fails=True))
    run_for(the_hub, clock, 1)
    assert the_hub.get("PTV.Calendar.Today.Title") == "Error loading calendar"


def test_the_values_are_kept_and_back_at_the_next_start(tmp_path):
    clock = Clock()
    the_hub = make_hub(tmp_path, clock)
    run_for(the_hub, clock, 1)
    saved = json.load(open(tmp_path / hub.CACHE_FILE))
    assert saved["PTV.Calendar.Today.Title"] == "item 0"
    assert saved["PTV.Weather.Temperature"] == "84°F"
    assert "PTV.Calendar" not in saved and "PTV.Weather" not in saved and "PTV.Channel99" not in saved
    again = make_hub(tmp_path, Clock())
    assert again.get("PTV.Calendar.Today.Title") == "item 0"
    assert again.get("PTV.Calendar") == ""


def test_saves_are_at_least_20_seconds_apart(tmp_path):
    clock = Clock()
    the_hub = make_hub(tmp_path, clock)
    run_for(the_hub, clock, 1)
    path = tmp_path / hub.CACHE_FILE
    first = path.stat().st_mtime_ns
    the_hub.set("PTV.Calendar.Today.Title", "changed")
    the_hub.save_cache()
    assert path.stat().st_mtime_ns == first
    clock.now += 21
    the_hub.save_cache()
    assert json.load(open(path))["PTV.Calendar.Today.Title"] == "changed"


def test_a_late_fetch_after_leaving_is_dropped(tmp_path):
    clock = Clock()
    held = []
    the_hub = make_hub(tmp_path, clock)
    the_hub.run = lambda work, done: held.append((work, done))
    run_for(the_hub, clock, 0.6)
    run_for(the_hub, clock, 0.2, channel=5)
    work, done = held.pop()
    done(work())
    run_for(the_hub, clock, 0.2, channel=5)
    assert the_hub.get("PTV.Test.PTV.Calendar") == ""


# -- the weather ------------------------------------------------------------------------------------

FORECAST = {
    "current": {"temperature_2m": 84.4, "weather_code": 1, "is_day": 1},
    "hourly": {"time": ["2026-12-08T%02d:00" % h for h in range(24)] + ["2026-12-09T%02d:00" % h for h in range(24)],
               "temperature_2m": [60 + h for h in range(48)],
               "weather_code": [0] * 20 + [61] * 28,
               "is_day": [1 if 7 <= h % 24 < 18 else 0 for h in range(48)]},
    "daily": {"time": ["2026-12-08", "2026-12-09"], "sunset": ["2026-12-08T17:32", "2026-12-09T17:33"]},
}


def make_weather(tmp_path, place="32839", sunset=True):
    asked = []

    def get(url):
        asked.append(url)
        if "geocoding" in url:
            return {"results": [{"latitude": 28.48, "longitude": -81.41, "name": "Orlando"}]}
        return json.loads(json.dumps(FORECAST))

    icons = tmp_path / "icons"
    icons.mkdir(exist_ok=True)
    (icons / "34-sunset.jpg").write_bytes(b"")
    forecast = weather.Weather(str(tmp_path), lambda: place, str(icons), sunset_icons=lambda: sunset, get=get)
    forecast.asked = asked
    return forecast


def test_the_weather_is_open_meteos_in_kodis_codes(tmp_path):
    forecast = make_weather(tmp_path)
    forecast.refresh(1000.0)
    values = forecast.props(dt.datetime(2026, 12, 8, 13, 10))
    assert values["PTV.Weather.Temperature"] == "84°F"
    assert values["PTV.Weather.Conditions"] == "Mostly Clear"
    assert values["PTV.Weather.CurrentIcon"] == "34.png"          # fair (day)
    assert values["PTV.Weather.Location"] == "Orlando"
    assert "latitude=28.48&longitude=-81.41" in forecast.asked[1]
    assert "temperature_unit=fahrenheit" in forecast.asked[1]


def test_the_hourly_strip_sits_on_the_fixed_marks(tmp_path):
    forecast = make_weather(tmp_path)
    forecast.refresh(1000.0)
    values = forecast.props(dt.datetime(2026, 12, 8, 13, 10))
    assert [values["PTV.Weather.Hour%d.Time" % i] for i in range(5)] == ["2pm", "5pm", "8pm", "11pm", "2am"]
    assert values["PTV.Weather.Hour0.Temp"] == "74°F"           # 14:00
    assert values["PTV.Weather.Hour0.Icon"] == "32.png"
    assert values["PTV.Weather.Hour2.Icon"] == "11.png"              # 20:00: light rain
    assert values["PTV.Weather.Hour2.Condition"] == "Light Rain"
    assert values["PTV.Weather.Hour4.Temp"] == "86°F"           # 02:00 the next day


def test_a_mark_with_no_forecast_near_it_is_left_blank(tmp_path):
    forecast = make_weather(tmp_path)
    forecast.refresh(1000.0)
    values = forecast.props(dt.datetime(2026, 12, 9, 20, 30))
    assert values["PTV.Weather.Hour0.Time"] == "11pm" and values["PTV.Weather.Hour0.Temp"] == "107°F"
    assert values["PTV.Weather.Hour1.Time"] == "2am" and values["PTV.Weather.Hour1.Temp"] == ""
    assert values["PTV.Weather.Hour1.Icon"] == ""


def test_sunset_pictures_near_sunset_only_when_they_are_there(tmp_path):
    forecast = make_weather(tmp_path)
    forecast.refresh(1000.0)
    near = dt.datetime(2026, 12, 8, 17, 0)
    assert forecast.sunset_icon("34.png", near) == "34-sunset.png"
    assert forecast.sunset_icon("32.png", near) == "32.png"          # no 32-sunset picture in this folder
    assert forecast.sunset_icon("34.png", dt.datetime(2026, 12, 8, 12, 0)) == "34.png"
    off = make_weather(tmp_path, sunset=False)
    off.refresh(1000.0)
    assert off.sunset_icon("34.png", near) == "34.png"


def test_the_place_is_looked_up_once_and_coordinates_are_taken_as_they_are(tmp_path):
    forecast = make_weather(tmp_path)
    forecast.refresh(1000.0)
    again = make_weather(tmp_path)
    again.refresh(1000.0)
    assert not any("geocoding" in url for url in again.asked)
    direct = make_weather(tmp_path, place="28.5,-81.4")
    direct.refresh(0.0)
    assert len(direct.asked) == 1 and "latitude=28.5&longitude=-81.4" in direct.asked[0]


def test_the_forecast_is_asked_for_every_half_hour_and_kept_when_it_fails(tmp_path):
    forecast = make_weather(tmp_path)
    forecast.refresh(1000.0)
    forecast.refresh(1000.0 + 600)
    assert len(forecast.asked) == 2                                   # the place, then the forecast once
    forecast.get = lambda url: (_ for _ in ()).throw(OSError("down"))
    forecast.refresh(1000.0 + 1900)
    assert forecast.props(dt.datetime(2026, 12, 8, 13, 10))["PTV.Weather.Temperature"] == "84°F"


def test_no_place_no_weather(tmp_path):
    forecast = make_weather(tmp_path, place="")
    forecast.refresh(0.0)
    assert forecast.props(dt.datetime(2026, 12, 8, 13, 0)) == {} and forecast.asked == []


def test_a_satellite_takes_the_masters_place():
    class Config:
        values = {"SatelliteMode": "true", "SatelliteMasterIP": "10.0.0.99"}

        def get(self, name):
            return self.values.get(name, "")

    output = b'<settings>\n    <setting id="WeatherZip" value="32839" />\n</settings>'
    asked = []
    found = weather.master_setting(Config(), "WeatherZip", "/x/settings.xml",
                                   check_output=lambda command, **kw: asked.append(command) or output)
    assert found == "32839" and asked[0][-2:] == ["root@10.0.0.99", "cat /x/settings.xml"]


# -- the calendar ------------------------------------------------------------------------------------

TODAY = dt.date(2026, 12, 8)


def utc_for_local(day, hour, minute):
    stamp = time.mktime(dt.datetime(day.year, day.month, day.day, hour, minute).timetuple())
    return dt.datetime.utcfromtimestamp(stamp).strftime("%Y-%m-%dT%H:%M:%SZ")


def arr_get(url, key, timeout):
    assert key == "KEY"
    if "/api/v3/series/" in url:
        number = int(url.rsplit("/", 1)[1])
        return {"title": {1: "The Show", 2: "Other Show"}[number],
                "images": [{"coverType": "poster", "remoteUrl": "http://sonarr/poster%d.jpg" % number}]}
    if ":8989" in url:
        return [
            {"seriesId": 1, "seasonNumber": 2, "episodeNumber": 3, "title": "Pilot",
             "airDateUtc": utc_for_local(TODAY, 21, 0), "hasFile": False},
            {"seriesId": 2, "seasonNumber": 1, "episodeNumber": 1, "title": "Begin",
             "airDateUtc": utc_for_local(TODAY + dt.timedelta(days=1), 20, 30), "hasFile": False},
            {"seriesId": 1, "seasonNumber": 2, "episodeNumber": 4, "title": "Next",
             "airDateUtc": utc_for_local(TODAY + dt.timedelta(days=3), 21, 0), "hasFile": True},
        ]
    return [
        {"title": "New Film", "year": 2026, "inCinemas": "2026-12-10T00:00:00Z", "hasFile": False,
         "images": [{"coverType": "poster", "remoteUrl": "http://radarr/film.jpg"}]},
        # out on disc long ago, in cinemas this week again: Paragon TV dated it in the past
        {"title": "Old Film", "year": 1999, "physicalRelease": "2000-01-01T00:00:00Z",
         "inCinemas": "2026-12-12T00:00:00Z", "hasFile": True},
        {"title": "Gone", "year": 2020, "physicalRelease": "2021-01-01", "digitalRelease": "2021-01-01"},
    ]


def calendar_page(tmp_path, items=()):
    settings = {"SonarrEnabled": "true", "SonarrURL": "http://nas:8989/", "SonarrAPIKey": "KEY",
                "RadarrEnabled": "true", "RadarrURL": "http://nas:7878", "RadarrAPIKey": "KEY"}
    return calendar.Calendar(lambda name: settings.get(name, ""), lambda: list(items),
                             lambda recorded: str(tmp_path / recorded.split("://", 1)[1]), get=arr_get,
                             today=lambda: TODAY)


def test_the_calendar_from_sonarr_and_radarr(tmp_path):
    show = tmp_path / "nas" / "TV" / "The Show"
    (show / "Season 2").mkdir(parents=True)
    (show / "tvshow.nfo").write_text("<tvshow/>")
    (show / "poster.jpg").write_bytes(b"")
    items = [LibraryItem(kind=EPISODES, file="nfs://nas/TV/The Show/Season 2/e1.mkv", showtitle="The Show")]
    page = calendar_page(tmp_path, items)
    data = page.fetch()
    values = page.props(data)
    assert values["PTV.Calendar.Today.Title"] == "The Show"
    assert values["PTV.Calendar.Today.Episode"] == "Pilot (S02E03)"
    assert values["PTV.Calendar.Today.Status"] == "Airing at 9:00 PM"
    assert values["PTV.Calendar.Today.Poster"] == str(show / "poster.jpg")        # the library's
    assert values["PTV.Calendar.Week.1"] == "Other Show S01E01 - Tomorrow"
    assert values["PTV.Calendar.Week.1.InLibrary"] == "false"
    assert values["PTV.Calendar.Week.2"] == "New Film (2026) - %s" % (TODAY + dt.timedelta(days=2)).strftime("%A")
    assert values["PTV.Calendar.Week.3"] == "The Show S02E04 - %s" % (TODAY + dt.timedelta(days=3)).strftime("%A")
    assert values["PTV.Calendar.Week.3.InLibrary"] == "true"
    assert values["PTV.Calendar.Week.4"] == "Old Film (1999) - %s" % (TODAY + dt.timedelta(days=4)).strftime("%A")
    assert values["PTV.Calendar.Week.5"] == ""
    statuses = {item.get("seriesTitle", item.get("title")): item["status"] for item in data}
    assert statuses["Other Show"] == "Tomorrow at 8:30 PM"
    assert statuses["Old Film"] == "Available"


def test_a_movie_whose_dates_have_all_passed_is_left_out():
    """The fix: Paragon TV took the physical release first, in the past, and listed it as this week."""
    assert calendar.release_date({"physicalRelease": "2000-01-01", "inCinemas": "2026-12-12"}, TODAY) \
        == dt.date(2026, 12, 12)
    assert calendar.release_date({"physicalRelease": "2026-12-09", "digitalRelease": "2026-12-08"}, TODAY) \
        == dt.date(2026, 12, 9)
    assert calendar.release_date({"physicalRelease": "2021-01-01"}, TODAY) is None


def test_the_calendar_turns_through_todays_and_says_so_when_nothing_is_on(tmp_path):
    page = calendar_page(tmp_path)
    data = page.fetch()
    values, index = page.rotate(data, 0)
    assert index == 0 and values["PTV.Calendar.Today.Title"] == "The Show"         # one item today
    assert page.props([])["PTV.Calendar.Today.Title"] == "No new releases today"
    assert page.props([])["PTV.Calendar.Today.Episode"] == "Check back tomorrow!"


def test_sonarr_off_or_without_a_key_is_not_asked():
    asked = []
    settings = {"SonarrEnabled": "true", "SonarrURL": "http://nas:8989", "SonarrAPIKey": "", "RadarrEnabled": "false"}
    page = calendar.Calendar(settings.get, lambda: [], lambda r: None,
                             get=lambda *a: asked.append(a) or [], today=lambda: TODAY)
    assert page.fetch() == [] and asked == [] and page.configured()


# -- recently added ---------------------------------------------------------------------------------

def test_recently_added_newest_first_with_the_shows_poster(tmp_path):
    media = tmp_path / "media"
    show = media / "TV" / "Show" / "Season 1"
    show.mkdir(parents=True)
    (show.parent / "tvshow.nfo").write_text("<tvshow/>")
    (show.parent / "poster.jpg").write_bytes(b"")
    films = media / "Movies" / "Film (2001)"
    films.mkdir(parents=True)
    (films / "Film (2001)-poster.jpg").write_bytes(b"")
    items = []
    stamp = 1_700_000_000
    for n in range(8):
        path = show / ("e%d.mkv" % n)
        path.write_bytes(b"")
        os.utime(path, (stamp + n * 100, stamp + n * 100))
        items.append(LibraryItem(kind=EPISODES, file="nfs://x/TV/Show/Season 1/e%d.mkv" % n, showtitle="Show",
                                 title="Ep %d" % n, season=1, episode=n, playcount=n % 2, plot="p" * 400))
    film = films / "Film (2001).mkv"
    film.write_bytes(b"")
    os.utime(film, (stamp + 1000, stamp + 1000))
    items.append(LibraryItem(kind=MOVIES, file="nfs://x/Movies/Film (2001)/Film (2001).mkv", title="Film"))
    items.append(LibraryItem(kind=SONGS, file="nfs://x/AUDIO/a.mp3", title="Song"))
    local = lambda recorded: str(media / recorded.split("nfs://x/", 1)[1])          # noqa: E731
    by_mtime = lambda path: os.stat_result((0,) * 8 + (os.stat(path).st_mtime, 0))     # noqa: E731
    page = recent.RecentlyAdded(str(tmp_path), lambda: items, local, stat=by_mtime)
    data = page.fetch()
    values = page.props(data)
    assert values["PTV.Recent.Featured.Title"] == "Film"
    assert values["PTV.Recent.Featured.Poster"] == str(films / "Film (2001)-poster.jpg")
    assert values["PTV.Recent.Featured.Subtitle"] == "2001"
    assert values["PTV.Recent.Featured.Watched"] == "False"
    rotated, index = page.rotate(data, 0)
    assert index == 1
    assert rotated["PTV.Recent.Featured.Title"] == "Show"
    assert rotated["PTV.Recent.Featured.EpisodeTitle"] == "Ep 7 (S01E07)"
    assert rotated["PTV.Recent.Featured.Poster"] == str(show.parent / "poster.jpg")
    assert rotated["PTV.Recent.Featured.Watched"] == "True"
    assert len(rotated["PTV.Recent.Featured.Plot"]) == 300 and rotated["PTV.Recent.Featured.Plot"].endswith("...")
    assert values["PTV.Recent.List.1"] == "Show - S01E03"
    assert values["PTV.Recent.List.4"] == "Show - S01E00"
    assert values["PTV.Recent.List.5"] == ""
    assert page.rotate(data, 4)[1] == 0                                          # round the first five
    # a file's date is kept: touching it later doesn't make it new
    os.utime(show / "e0.mkv", (stamp + 5000, stamp + 5000))
    assert recent.RecentlyAdded(str(tmp_path), lambda: items, local, stat=by_mtime).fetch()[0]["title"] == "Film"


def test_nothing_added(tmp_path):
    page = recent.RecentlyAdded(str(tmp_path), lambda: [], lambda r: None)
    assert page.props(page.fetch()) == {"PTV.Recent.Featured.Title": "No Recent Additions"}


# -- the spotlight -----------------------------------------------------------------------------------

def channel(name, items, position=0, offset=0, accessed=0, valid=True):
    found = Channel(playlist=Playlist(items))
    found.name, found.playlistPosition, found.showTimeOffset = name, position, offset
    found.lastAccessTime, found.isValid = accessed, valid
    return found


def test_whats_airing_from_now_to_midnight():
    now = time.mktime(dt.datetime(2026, 12, 8, 20, 0).timetuple())
    shows = channel("Comedy TV", [PlaylistItem(1800, "nfs://x/TV/a.mkv", "", "A", "1x01. One"),
                                  PlaylistItem(600, "nfs://x/TV/b.mkv", "", "B", "1x02. Two"),
                                  PlaylistItem(3600, "nfs://x/TV/c.mkv", "", "C", "1x03. Three")],
                    position=0, offset=600, accessed=now)
    bumpers = channel("Bumpers", [PlaylistItem(3600, "nfs://x/b.mkv")], accessed=now)
    found = spotlight.airing([shows, bumpers], now)
    # item 0 began 10 minutes ago; item 1 is too short; item 2 at 20:30
    # (each item once, at its next airing from where the channel is: item 0 began at 19:50 and isn't counted
    # again, as Paragon TV)
    assert [(n, p) for n, _, p, _ in found] == [(1, 2)]
    assert dt.datetime.fromtimestamp(found[0][3]).strftime("%H:%M") == "20:30"


def test_the_spotlight_is_an_episode_audio_an_episode_a_movie_and_an_episode(tmp_path):
    now = time.mktime(dt.datetime(2026, 12, 8, 10, 0).timetuple())
    tv = channel("Drama TV", [PlaylistItem(1800, "nfs://x/TV/Show/S01/e%d.mkv" % n, "plot", "Show",
                                           "1x%02d. Ep" % n) for n in range(20)], accessed=now)
    films = channel("Action Movies", [PlaylistItem(5400, "nfs://x/Movies/Film %d - PG-13 - Action - 1080p (20%02d).mkv"
                                                   % (n, n), "a film", "Film %d" % n) for n in range(5)], accessed=now)
    audio = channel("Music Genre - Cinematic", [PlaylistItem(1800, "nfs://x/AUDIO/Artist/Album/t%d.mp3" % n,
                                                             "", "Track %d" % n) for n in range(5)], accessed=now)
    logos = tmp_path / "logos"
    logos.mkdir()
    (logos / "Drama TV.png").write_bytes(b"")
    (logos / "Music Genre - Cinematic.png").write_bytes(b"")
    import random
    page = spotlight.Spotlight(lambda: [tv, films, audio], str(tmp_path), lambda name: "", lambda r: None,
                               str(logos), "/icon.png", clock=lambda: now, rng=random.Random(4))
    data = page.fetch()
    assert [row["type"] for row in data[:5]] == ["episode", "audio", "episode", "movie", "episode"]
    assert len(data) == 20                                       # 2 movies + 3 audio + 15 TV
    values = page.props(data)
    assert values["PTV.Recommendations.Featured.Type"] == "TV Show"
    assert values["PTV.Recommendations.Featured.EpisodeTitle"] == "Ep"
    assert values["PTV.Recommendations.GenreArtwork"] == str(logos / "Drama TV.png")
    assert values["PTV.Recommendations.AirtimeInfo"].startswith("TUESDAY - ")
    assert values["PTV.Recommendations.AirtimeInfo"].endswith(" - CHANNEL 1")
    sound, _ = page.rotate(data, 0)
    assert sound["PTV.Recommendations.Featured.Type"] == "Audio Track"
    assert sound["PTV.Recommendations.Featured.Subtitle"] == "Artist - Album"
    assert sound["PTV.Recommendations.GenreArtwork"] == str(logos / "Music Genre - Cinematic.png")
    film, _ = page.rotate(data, 2)
    assert film["PTV.Recommendations.Featured.Type"] == "Movie"
    assert film["PTV.Recommendations.Featured.MPAA"] == "PG-13"
    assert film["PTV.Recommendations.GenreArtwork"] == "/icon.png"     # no "Action Movies.png" here


def test_excluded_genres_are_left_out_and_nothing_left_says_so(tmp_path):
    now = time.mktime(dt.datetime(2026, 12, 8, 10, 0).timetuple())
    tv = channel("Drama TV", [PlaylistItem(1800, "nfs://x/TV/e.mkv", "", "Show", "1x01. Ep")], accessed=now)
    (tmp_path / "excluded_recommendation_genres.json").write_text(json.dumps({"tv": ["Drama"]}))
    page = spotlight.Spotlight(lambda: [tv], str(tmp_path), lambda name: "", lambda r: None, str(tmp_path), "",
                               clock=lambda: now)
    assert page.fetch() == []
    assert page.props([])["PTV.Recommendations.Featured.Title"] == "No Unwatched Content"


# -- the server ----------------------------------------------------------------------------------------

DF = """/dev/md1p1       11T  9.5T  1.5T  87% /mnt/disk1
/dev/md2p1       11T  4.0T  7.0T  37% /mnt/disk2
/dev/nvme0n1p1  932G  210G  722G  23% /mnt/cache
shfs             22T   14T  8.5T  61% /mnt/user
shfs             22T   14T  8.5T  61% /mnt/user0
"""
SENSORS = "coretemp-isa-0000\nCPU Temp:     +40.0°C  (high = +80.0°C)\nnvme-pci\nComposite:    +35.9°C\n"


def test_the_servers_figures_over_one_ssh():
    outputs = [DF, SENSORS, " 10:01:02 up 12 days,  3:04,  0 users,  load average: 0.52, 0.40, 0.33\n", "12", "43"]
    asked = []

    def run(command, timeout):
        asked.append(command)
        return "".join("%s\n%s0\n" % (out, server.MARK) for out in outputs).encode()

    values = server.ServerStats(run=run).fetch()
    assert asked[0][0] == "ssh" and "BatchMode=yes" in asked[0] and asked[0][-2] == "root@10.0.0.39"
    assert values["PTV.ServerStats.Name"] == "DIVINITY"
    assert values["PTV.ServerStats.Uptime"] == "12 days, 3:04"
    assert values["PTV.ServerStats.CPUTemp"] == "104°F"
    assert values["PTV.ServerStats.Cache.Temp"] == "96°F"
    assert values["PTV.ServerStats.CPUUsage"] == "12%" and values["PTV.ServerStats.RAMUsage"] == "43%"
    assert values["PTV.ServerStats.Disk.1.Name"] == "Disk 1" and values["PTV.ServerStats.Disk.1.Percent"] == "87"
    assert values["PTV.ServerStats.Array.Total"] == "22T" and values["PTV.ServerStats.Array.Percent"] == "61"
    assert values["PTV.ServerStats.Cache.Used"] == "210G"
    assert "PTV.ServerStats.Disk.3.Name" not in values


def test_a_server_that_doesnt_answer_changes_nothing():
    def run(command, timeout):
        raise subprocess.CalledProcessError(255, command, output=b"")
    assert server.ServerStats(run=run).fetch() == {}


# -- the library (Paragon TV's MySQL page) ---------------------------------------------------------------

def test_the_library_totals_and_the_other_boxes(tmp_path):
    items = [LibraryItem(kind=MOVIES, file="m%d" % n) for n in range(3)]
    items += [LibraryItem(kind=EPISODES, file="e%d" % n, showtitle="Show %d" % (n % 2)) for n in range(5)]
    items += [LibraryItem(kind=SONGS, file="s")]
    settings = {"SlaveIP1": "10.0.0.35", "SlaveIP2": "10.0.0.95"}
    answers = {"10.0.0.35": (True, "bedroom"), "10.0.0.95": (False, "")}
    page = library.LibraryStats(lambda: items, lambda name: settings.get(name, ""), started=0.0,
                                clock=lambda: 3 * 86400 + 3600 * 4 + 300, answers=answers.get, sample=0.01)
    values = page.fetch()
    assert values["PTV.MySQLStats.Name"] == "PR7-TV"
    assert values["PTV.MySQLStats.Uptime"] == "3 days, 4:05"
    assert (values["PTV.MySQLStats.Movies"], values["PTV.MySQLStats.TVShows"], values["PTV.MySQLStats.Episodes"],
            values["PTV.MySQLStats.Files"]) == ("3", "2", "5", "9")
    assert values["PTV.MySQLStats.Client.1.Name"] == "BEDROOM" and values["PTV.MySQLStats.Client.1.Online"] == "true"
    assert values["PTV.MySQLStats.Client.2.Name"] == "10.0.0.95" and values["PTV.MySQLStats.Client.2.Online"] == "false"
    assert values["PTV.MySQLStats.Client.3.Name"] == ""
    assert values["PTV.MySQLStats.ActiveConnections"] == "1"
    satellite = library.LibraryStats(lambda: items, {"SatelliteMode": "true", "SatelliteMasterIP": "10.0.0.99"}.get,
                                     started=0.0, answers=lambda ip: (True, "pr7tv"), sample=0.01)
    assert satellite.fetch()["PTV.MySQLStats.Client.1.Name"] == "MASTER"


# -- the box ------------------------------------------------------------------------------------------------

def test_the_box_page_reads_as_paragon_tvs():
    stats = {"hostname": "pr7tv-master", "uptime": "2 days, 4:05", "cpu": {"temperature": "52",
             "core_usage": [12, 3, 0, 7]}, "kodi": {"status": "Running", "cpu_percent": 7},
             "memory": {"percent": 31}, "network": {"rx_mb": 1234, "tx_mb": 56, "ip_address": "10.0.0.99"},
             "libreelec_version": "13.2", "storage": {"root": {"used": "9.1G", "total": "58G", "percent": 16}}}
    values = boxstats.props(stats)
    assert values["PTV.KodiBoxStats.Name"] == "PR7TV-MASTER"
    assert values["PTV.KodiBoxStats.Uptime"] == "Uptime: 2 days, 4:05"
    assert values["PTV.KodiBoxStats.CPUTemp"] == "CPU Temp: 52C"
    assert values["PTV.KodiBoxStats.KodiStatus"] == "PR7-TV: Running (7% CPU)"
    assert values["PTV.KodiBoxStats.MemoryUsage"] == "Memory: 31%"
    assert values["PTV.KodiBoxStats.NetworkIO"] == "Network: RX 1234MB TX 56MB"
    assert values["PTV.KodiBoxStats.LibreELECVersion"] == "Debian: 13.2"
    assert values["PTV.KodiBoxStats.RootUsage"] == "Root: 9.1G / 58G (16%)"
    assert values["PTV.KodiBoxStats.Core3"] == "Core 3: 7%" and values["PTV.KodiBoxStats.Core4"] == ""


def test_the_box_figures_here_and_from_the_master():
    here = boxstats.collect(pid=os.getpid(), sample=0.05)
    assert here["hostname"] and here["kodi"]["status"] == "Running"
    assert "%" not in str(here["memory"]["percent"])
    asked = []
    page = boxstats.BoxStats(lambda: "10.0.0.99",
                             run=lambda command, timeout: asked.append(command) or b'noise\n{"hostname": "m"}\n')
    assert page.fetch() == {"hostname": "m"}
    assert asked[0][-2] == "root@10.0.0.99" and "-m pr7tv.channel99.boxstats" in asked[0][-1]
    assert boxstats.uptime_text(45 * 60) == "45 min" and boxstats.uptime_text(86400 + 61) == "1 day, 1 min"
    assert boxstats.size_text(9.1 * 1024 ** 3) == "9.1G" and boxstats.size_text(58 * 1024 ** 3) == "58G"


# -- knowledge -------------------------------------------------------------------------------------------------

ARTICLE = """<html><head><style>.x{}</style></head><body><img src="./I/Wiki_logo.png"><img src="./I/icon_20px.jpg">
<img src="./I/Portrait_of_him.jpg"><img src="./I/Diagram.svg"><img src="./I/Wide_view_of_the_bay.jpg">
<p>Short.</p><p>The <b>Great Emu War</b>[1] was a nuisance wildlife management military operation — in 1932
in Western Australia.[citation needed]</p><p>Its café had a temperature of 40° on the day it ended, long story.</p>
<a href="x" title="Category:Wars">x</a></body></html>"""


def test_an_article_cleaned_as_paragon_tv_does():
    found = knowledge.parse(ARTICLE, "The_Great_Emu_War", "http://10.0.0.39:8080/content/book/A/The_Great_Emu_War")
    assert found["title"] == "The Great Emu War"
    assert found["image"] == "http://10.0.0.39:8080/content/book/A/I/Wide_view_of_the_bay.jpg"
    assert found["text"].startswith("The Great Emu War was a nuisance wildlife management military operation -- in 1932")
    assert "[" not in found["text"] and "cafe" in found["text"] and "40 degrees" in found["text"]
    assert "Short." not in found["text"]
    assert found["categories"] == ["Wars"]


def test_kiwix_addresses_paragon_tvs_first_then_the_usual_ones():
    tried = []

    def get(url):
        tried.append(url)
        if "/A/" not in url:
            raise OSError("404")
        return ARTICLE, url

    page = knowledge.Knowledge(get=get, today=lambda: TODAY)
    found = page.article("Solo:_A_Star_Wars_Story")
    base = "http://10.0.0.39:8080/content/wikipedia_en_all_maxi_2025-08"
    assert tried == [base + "/S/Solo:_A_Star_Wars_Story", base + "/A/Solo:_A_Star_Wars_Story"]
    assert found["title"] == "Solo: A Star Wars Story"
    values = page.props(dict(found, source="Wikipedia"))
    assert values["PTV.Wikipedia.Date"] == "December 2026"
    assert values["PTV.Wikipedia.WordCount"].endswith(" words")


def test_knowledge_takes_its_sources_in_turn_and_no_wikipedia_article_twice():
    page = knowledge.Knowledge(get=lambda url: (ARTICLE, url), today=lambda: TODAY)
    sources = [page.fetch()["source"] for _ in range(5)]
    assert sources == ["Wikipedia", "Fun Facts", "Trivia", "Unsolved Mysteries", "Wikipedia"]
    assert len(page.viewed) == 2 and page.viewed[0] != page.viewed[1]
    assert len(page.everything) == 2014


def test_no_article_no_change():
    page = knowledge.Knowledge(get=lambda url: (_ for _ in ()).throw(OSError("down")))
    assert page.fetch() is None and page.props(None) == {} and page.viewed == []


def test_the_weather_pictures_are_paragon_tvs_own_files():
    """0.0.58's JPEG copies were visibly softer than Paragon TV's pictures (the owner): the PNGs ship unchanged."""
    folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pr7tv", "ui", "media", "weather")
    names = sorted(os.listdir(folder))
    assert len(names) == 29 and all(name.endswith(".png") for name in names)
    for name in ("32.png", "32-sunset.png", "11.png", "4.png"):
        with open(os.path.join(folder, name), "rb") as handle:
            assert handle.read(8) == b"\x89PNG\r\n\x1a\n"
