"""Channel 99's pages in turn (Overlay.startChannel99PageCycling, cycleChannel99Pages, stopChannel99PageCycling,
the show / hide of each page, and the panel-data cache).

Tuned to 99: half a second, then the calendar; each page is fetched, shown for its time, hidden, and 0.3 s
later (Paragon TV's pause, LOADING BG showing) the next one is fetched and shown. The calendar, recently
added, spotlight and server pages put themselves up before their fetch (with the last values meanwhile) and
the weather with them; the library, box and knowledge pages only once they have their values. The page's
time counts from when its fetch is done, as Paragon TV's timer was started after its blocking fetch.

The values are Kodi home-window properties under Paragon TV's names (`props`), drawn by Channel99.qml. Those
with the page-data prefixes (not the on / off ones) are kept in channel99_cache.json, at most every 20 s, so
the first tune after a start shows the last values straight away.

Fixed (the owner, 2026-12-08): leaving 99 puts the weather away too (Paragon TV left PTV.Weather up after
the library, box and knowledge pages, invisible, and the next Back or Select went to taking it down); tuning
99 again takes the page that's up down before starting over from the calendar (Paragon TV left it drawn).
"""

import collections
import datetime as _dt
import json
import logging
import os
import threading
import time as _time

log = logging.getLogger("pr7tv.channel99")

CHANNEL = 99
ORDER = ("calendar", "recentlyadded", "recommendations", "serverstats", "mysqlstats", "kodiboxstats", "knowledge")
SETTLE = 0.5
TRANSITION = 0.3
CACHE_FILE = "channel99_cache.json"
CACHE_MIN_INTERVAL = 20.0
CACHE_PREFIXES = ("PTV.Calendar.", "PTV.Weather.", "PTV.Recent.", "PTV.RecentlyAdded.", "PTV.Recommendations.",
                  "PTV.Wikipedia.", "PTV.ComingUp.", "PTV.FavoriteShow.", "PTV.MySQLStats.", "PTV.KodiBoxStats.",
                  "PTV.ServerStats.", "PTV.Knowledge.")
# Each page: does it put the weather up (and refresh it), take it down when hidden, what its gate is set to
# when hidden, and does it go up only after its fetch.
PAGES = {
    "calendar": dict(weather=True, clear_weather=True, hidden="false", after=False),
    "recentlyadded": dict(weather=True, clear_weather=True, hidden="false", after=False),
    "recommendations": dict(weather=True, clear_weather=False, hidden="false", after=False),
    "serverstats": dict(weather=True, clear_weather=False, hidden="", after=False),
    "mysqlstats": dict(weather=False, clear_weather=False, hidden="", after=True),
    "kodiboxstats": dict(weather=False, clear_weather=False, hidden="false", after=True),
    "knowledge": dict(weather=False, clear_weather=False, hidden="false", after=True),
}
CALENDAR_ERROR = {"PTV.Calendar.Today.Title": "Error loading calendar",
                  "PTV.Calendar.Today.Episode": "Check logs for details",
                  "PTV.Calendar.Today.Status": "", "PTV.Calendar.Today.Poster": ""}


def in_thread(work, done):
    threading.Thread(target=lambda: done(work()), name="channel 99", daemon=True).start()


class Hub:
    def __init__(self, pages, weather, data_dir, clock=_time.time, notify=lambda message, seconds=3.0: None,
                 run=in_thread):
        """pages: name -> the page (calendar.Calendar ...); weather: weather.Weather; run(work, done): do
        work() somewhere and hand its result to done() (a thread; the tests do it there and then)."""
        self.pages = pages
        self.weather = weather
        self.data_dir = data_dir
        self.clock = clock
        self.notify = notify
        self.run = run
        self.props = {}
        self.dirty = False
        self.saved_at = None
        self.results = collections.deque()
        self.active = False
        self.tunes = None
        self.page = None              # the page being shown (or fetched for)
        self.data = {}                # each page's last fetch
        self.token = 0                # bumped to drop fetches that come back after the pages were stopped
        self.start_at = None          # the first page, once playback has settled
        self.show_at = None           # (when, page): the next page, after the transition
        self.next_at = None           # when the page that's up gives way
        self.fetching = None          # the page whose fetch is out
        self.rotation = None          # [when, every, index]
        self.force_save = False
        self.load_cache()

    # -- properties and the cache -----------------------------------------------------------

    def set(self, name, value):
        value = "" if value is None else str(value)
        if self.props.get(name) == value:
            return
        self.props[name] = value
        if name.startswith(CACHE_PREFIXES):
            self.dirty = True

    def update(self, values):
        for name, value in (values or {}).items():
            self.set(name, value)

    def get(self, name):
        return self.props.get(name, "")

    def load_cache(self):
        try:
            with open(os.path.join(self.data_dir, CACHE_FILE), encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for name, value in data.items():
                if isinstance(name, str) and name.startswith(CACHE_PREFIXES):
                    self.props[name] = "" if value is None else str(value)

    def save_cache(self, force=False):
        if not self.dirty:
            return
        now = self.clock()
        if not force and self.saved_at is not None and now - self.saved_at < CACHE_MIN_INTERVAL:
            return
        kept = {name: value for name, value in self.props.items() if name.startswith(CACHE_PREFIXES)}
        if not kept:
            return
        path = os.path.join(self.data_dir, CACHE_FILE)
        try:
            with open(path + ".tmp", "w", encoding="utf-8") as handle:
                json.dump(kept, handle)
            os.replace(path + ".tmp", path)
            self.dirty, self.saved_at = False, now
        except OSError as error:
            log.warning("channel 99: couldn't keep %s: %s", path, error)

    # -- tuning -----------------------------------------------------------------------------

    def follow(self, channel, tunes):
        """Every redraw: the channel on now and how many times the television has tuned (setChannel)."""
        now = self.clock()
        if channel == CHANNEL:
            if not self.active:
                self.active, self.tunes = True, tunes
                self.set("PTV.Channel99", "true")
                self.start_at = now + SETTLE
            elif tunes != self.tunes:
                self.tunes = tunes
                if self.showing() not in ("calendar", "recentlyadded"):
                    self._halt()                  # the fix: what's up comes down first
                    self.start_at = now + SETTLE
        elif self.active:
            self.stop()

    def showing(self):
        """The page whose gate is up, or None."""
        for name in ORDER:
            if self.get(self.pages[name].gate) == "true":
                return name
        return None

    def _halt(self):
        """Stop the turns and take the page down (stopChannel99PageCycling's hides)."""
        self.token += 1
        self.start_at = self.show_at = self.next_at = self.fetching = self.rotation = None
        for name in ORDER:
            if self.get(self.pages[name].gate) == "true" or self.page == name:
                self._hide(name)
        self.page = None

    def stop(self):
        """Off channel 99: the pages stop and come down, the weather too (the fix)."""
        self._halt()
        self.active = False
        self.set("PTV.Weather", "false")
        self.set("PTV.Channel99", "")

    def end(self):
        """The television going off (end()): every gate down."""
        self.stop()
        for name in ORDER:
            self.set(self.pages[name].gate, "false")
        self.set("PTV.Weather", "false")
        self.set("PTV.Channel99", "false")

    # -- the pages ----------------------------------------------------------------------------

    def _hide(self, name):
        spec, page = PAGES[name], self.pages[name]
        self.set(page.gate, spec["hidden"])
        if spec["clear_weather"]:
            self.set("PTV.Weather", "false")
        if hasattr(page, "blank"):
            self.update(page.blank())

    def _show(self, name):
        now = self.clock()
        spec, page = PAGES[name], self.pages[name]
        self.page = name
        self.rotation = None
        if name == "calendar" and not page.configured():
            # Paragon TV's notice; the page stays down (LOADING BG) for its time
            self.notify("Sonarr/Radarr not configured", 3.0)
            self.next_at = now + page.seconds
            return
        if not spec["after"]:
            self.set(page.gate, "true")
        if spec["weather"]:
            self.set("PTV.Weather", "true")
        token, weather = self.token, self.weather

        def work():
            local_now = _dt.datetime.fromtimestamp(self.clock())
            weather_props = None
            if spec["weather"] and weather is not None:
                weather.refresh(self.clock())
                weather_props = weather.props(local_now)
            try:
                return weather_props, page.fetch(), None
            except Exception as error:             # noqa: BLE001 - logged; the page shows what it can
                log.exception("channel 99: the %s page's fetch failed", name)
                return weather_props, None, error

        self.fetching = name
        self.run(work, lambda result: self.results.append((token, name, result)))

    def _fetched(self, name, result):
        now = self.clock()
        weather_props, data, error = result
        spec, page = PAGES[name], self.pages[name]
        self.fetching = None
        self.update(weather_props)
        if error is not None:
            if name == "calendar":
                self.update(CALENDAR_ERROR)
        else:
            self.data[name] = data
            self.update(page.props(data))
        if spec["after"]:
            self.set(page.gate, "true")
        if getattr(page, "rotate_first", None):
            self.rotation = [now + page.rotate_first, page.rotate_every, 0]
        self.next_at = now + page.seconds
        self.save_cache(force=self.force_save)
        self.force_save = False

    def _drain(self):
        while self.results:
            token, name, result = self.results.popleft()
            if token == self.token and self.active and name == self.fetching:
                self._fetched(name, result)

    def tick(self):
        """Every redraw: fetches that came back, rotations, the turn of the pages."""
        self._drain()
        if not self.active:
            return
        now = self.clock()
        if self.start_at is not None and now >= self.start_at:
            self.start_at = None
            self.force_save = True
            self._show("calendar")
            self._drain()
        if self.rotation and now >= self.rotation[0] and self.page:
            page = self.pages[self.page]
            values, self.rotation[2] = page.rotate(self.data.get(self.page), self.rotation[2])
            self.update(values)
            self.rotation[0] = now + self.rotation[1]
        if self.next_at is not None and now >= self.next_at and self.fetching is None:
            self.next_at = None
            following = ORDER[(ORDER.index(self.page) + 1) % len(ORDER)] if self.page else "calendar"
            self._hide(self.page)
            self.rotation = None
            self.show_at = (now + TRANSITION, following)
        if self.show_at is not None and now >= self.show_at[0]:
            following, self.show_at = self.show_at[1], None
            self._show(following)
            self._drain()

    def view(self):
        """The properties for the window (a copy)."""
        return dict(self.props)
