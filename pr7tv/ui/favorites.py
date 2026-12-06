"""Favorite shows: Paragon TV's Overlay favorites (no Qt).

- **The list**: favorite_shows.json in the data folder ({"shows": [...]}; loadFavoriteShows: the settings'
  FavoriteShowsList only if reading the file fails), saved to both (saveFavoriteShows).
- **The scan** (scanEPGForFavorites): every channel walked from its anchor to now, then the next 30 minutes
  looked through for items whose show (the item's title) is a favorite, whatever the case; the earliest
  airing of each kept: {show: (channel, start, end, title in lower case)}. Run 10 s after the television
  comes on and every 60 s after, but only if there were favorites when it came on (Paragon TV started its
  timer only then); and once more after shows are added. Each scan writes favorite_shows_schedule.txt.
- **The pop-up** (checkFavoriteShowNotifications / showFavoriteShowNotification): with
  EnableFavoriteShows, a favorite starting within the next 60 seconds (or up to a minute ago), not shown for
  it within FavoriteShowsCooldown minutes. **The owner's choice: 60 seconds before, on the second** (Paragon
  TV used FavoriteShowAdvance, 5 minutes, and only checked at each scan, so up to a minute late): the last
  scan's airings are checked every tick, and FavoriteShowAdvance isn't read. **Nor when it's on the channel
  being watched** (the owner's choice too): nothing shows, and it isn't counted as shown, so switching away
  before it starts still brings the pop-up. the overlay's favorite group (TVOverlay.xml) for 15 s,
  with the show's art (the library's, by title "contains"; else the channel's landscape logo, its logo, the
  icon), its title and channel (number and logo). Select jumps there, Back dismisses (the overlay's
  onAction, before anything else).
- **The menus** (showFavoritesMenu, manageFavoriteShows, addShowFromLibrary, viewUpcomingFavorites):
  generators like the speed dial's, yielding Kodi dialogs: ("select", heading, labels), ("multiselect",
  heading, labels, preselect), ("yesno", heading, text), ("ok", heading, text), ("note", message) for a
  Kodi notification, ("tune", channel) to change channel and carry on. "Add Show Manually" (Kodi's
  keyboard) isn't ported: the owner doesn't use it.
"""

import json
import os
import time as _time

from ..engine.library import EPISODES
from .speeddial import find_show_art, natural_key
from .state import ascii_name

SCAN_EVERY = 60.0
FIRST_SCAN = 10.0
POPUP_SECONDS = 15.0
ALERT_BEFORE = 60          # seconds before a favorite starts (the owner's choice)
LOOK_AHEAD = 1800


def load_shows(data_dir, config):
    path = os.path.join(data_dir, "favorite_shows.json")
    try:
        if os.path.exists(path):
            with open(path) as handle:
                return list(json.load(handle).get("shows", []))
    except (OSError, ValueError, AttributeError):
        shows = config.get("FavoriteShowsList")
        return [s.strip() for s in shows.split(",") if s.strip()] if shows else []
    return []


def scan(tv, favorites, now):
    """scanEPGForFavorites: {show: (channel, start, end, title)} of the next 30 minutes."""
    found = {}
    if not favorites:
        return found
    wanted = [(show, show.lower()) for show in favorites]
    for number in range(1, tv.max_channels + 1):
        channel = tv.channels[number - 1]
        if not channel.isValid or channel.totalDuration() <= 0:
            continue
        position, offset = channel.playlistPosition, channel.showTimeOffset
        behind = now - channel.lastAccessTime
        while behind > 0:
            length = channel.itemDuration(position)
            if offset + behind < length:
                break
            behind -= length - offset
            offset = 0
            position = (position + 1) % channel.playlist.size()
        scanned, at, into, on_now = 0, position, offset + behind, True
        while scanned < LOOK_AHEAD:
            item = channel.playlist.item(at)
            title, length = item.title.lower(), item.duration
            if on_now:
                until_end = max(0, length - into)
                start = now - into
            else:
                start = now + scanned
                until_end = length
            for show, lower in wanted:
                if lower == title and (show not in found or found[show][1] > start):
                    found[show] = (number, start, start + length, title)
            if on_now:
                scanned += until_end
                on_now = False
            else:
                scanned += length
            at = (at + 1) % channel.playlist.size()
    return found


def schedule_text(found, tv, now, generated):
    """favorite_shows_schedule.txt (saveFavoriteShowsSchedule)."""
    lines = ["PseudoTV Favorite Shows Schedule", "Generated: %s" % generated, "=" * 50, ""]
    if not found:
        lines.append("No favorite shows found in the next 30 minutes.")
    else:
        for show, (number, start, end, title) in sorted(found.items(), key=lambda kv: kv[1][1]):
            name = tv.channels[number - 1].name if number <= tv.max_channels else "Unknown"
            lines += ["Show: %s" % title, "Channel: %d - %s" % (number, name),
                      "Start Time: %s" % _time.strftime("%Y-%m-%d %H:%M:%S", _time.localtime(start))]
            until = start - now
            if until > 0:
                minutes = int(until / 60)
                lines.append("Starts in: %d minutes" % minutes if minutes > 0 else "Starting now!")
            else:
                lines.append("Already started")
            lines += ["-" * 30, ""]
    lines += ["", "Next scan in %d minutes" % (SCAN_EVERY / 60)]
    return "\n".join(lines) + "\n"


class Favorites:
    def __init__(self, tv, config, data_dir, logos_dir, icon, library_items=lambda: [],
                 local_path=lambda recorded: None, clock=_time.time):
        self.tv = tv
        self.config = config
        self.data_dir = data_dir
        self.logos_dir = logos_dir
        self.icon = icon
        self.library_items = library_items
        self.local_path = local_path
        self.clock = clock
        self.shows = load_shows(data_dir, config)
        self.next_airing = {}
        self.last_notified = {}
        self.popup = None                 # what the pop-up shows, while it's up
        self.popup_until = 0.0
        # the scan timer runs only if there were favorites when the television came on
        self.next_scan = clock() + FIRST_SCAN if self.shows else None

    # -- the list ----------------------------------------------------------------------------

    def save(self):
        data = {"shows": self.shows, "version": "1.0", "lastUpdated": _time.strftime("%Y-%m-%d %H:%M:%S")}
        try:
            with open(os.path.join(self.data_dir, "favorite_shows.json"), "w") as handle:
                json.dump(data, handle, indent=2)
            self.config.set_addon("FavoriteShowsList", ", ".join(self.shows))
        except OSError:
            pass

    # -- the scan and the pop-up ---------------------------------------------------------------

    def tick(self):
        """Every couple of seconds: the scan when it's due, and the pop-up's time."""
        now = self.clock()
        if self.popup and now >= self.popup_until:
            self.hide()
        if self.next_scan is not None and now >= self.next_scan:
            self.rescan()
            self.next_scan = self.clock() + SCAN_EVERY
        elif self.next_airing and self.shows:
            self.check(now)            # between scans too, so the pop-up comes 60 s before, on time

    def rescan(self):
        now = self.clock()
        if not self.shows:
            return
        self.next_airing = scan(self.tv, self.shows, now)
        self.check(now)
        try:
            with open(os.path.join(self.data_dir, "favorite_shows_schedule.txt"), "w") as handle:
                handle.write(schedule_text(self.next_airing, self.tv, now, _time.strftime("%Y-%m-%d %H:%M:%S")))
        except OSError:
            pass

    def check(self, now):
        """checkFavoriteShowNotifications."""
        if self.config.get("EnableFavoriteShows") != "true":
            return
        before = ALERT_BEFORE
        cooldown = int(self.config.get("FavoriteShowsCooldown")) * 60
        for show, (number, start, end, title) in self.next_airing.items():
            until = start - now
            if show not in self.shows:
                continue               # taken off the list since the scan
            if number == self.tv.current:
                continue               # on the channel being watched: no pop-up (the owner's choice)
            if -60 < until <= before and now - self.last_notified.get(show, 0) > cooldown:
                self.show_popup(show, number, until, title)
                self.last_notified[show] = now

    def _logo(self, name, suffix=""):
        path = os.path.join(self.logos_dir, ascii_name(name) + suffix + ".png")
        return path if os.path.exists(path) else ""

    def show_popup(self, show, number, until, title):
        """showFavoriteShowNotification."""
        name = self.tv.channels[number - 1].name
        image = (find_show_art(show, None, self.library_items(), self.local_path)
                 or self._logo(name, "_landscape") or self._logo(name) or self.icon)
        minutes = int(until / 60)
        self.popup = {"title": title, "channel": number, "image": image, "logo": self._logo(name),
                      "time": "Starting Now" if minutes <= 1 else "Starts in %d minutes" % minutes}
        self.popup_until = self.clock() + POPUP_SECONDS

    def hide(self):
        self.popup = None

    def pending_channel(self):
        return self.popup["channel"] if self.popup else 0

    # -- the menus ---------------------------------------------------------------------------

    def menu(self):
        """showFavoritesMenu."""
        while True:
            options = ["Manage Favorite Shows"] + (["View Upcoming Airings"] if self.shows else []) + ["Exit"]
            choice = yield ("select", "Favorite Shows (%d shows)" % len(self.shows), options)
            if choice < 0 or options[choice] == "Exit":
                return None
            if options[choice] == "Manage Favorite Shows":
                yield from self.manage()
            else:
                yield from self.upcoming()

    def manage(self):
        """manageFavoriteShows."""
        while True:
            options = ["Add Show from Library", "Add Show Manually"]
            if self.shows:
                options += ["-" * 30] + sorted(self.shows) + ["-" * 30, "Clear All"]
            options.append("Done")
            choice = yield ("select", "Manage Favorite Shows", options)
            if choice < 0 or options[choice] == "Done":
                return
            picked = options[choice]
            if picked == "Add Show from Library":
                yield from self.add_from_library()
            elif picked == "Add Show Manually":
                yield ("note", "Typing a show's name isn't in PR7-TV yet", "PR7-TV")
            elif picked == "Clear All":
                if (yield ("yesno", "Clear All", "Remove all favorite shows?")):
                    self.shows = []
                    self.save()
            elif picked in self.shows:
                if (yield ("yesno", "Remove Show", 'Remove "%s" from favorites?' % picked)):
                    self.shows.remove(picked)
                    self.save()

    def add_from_library(self):
        """addShowFromLibrary: the library's shows by title, with their episode counts, ticked if favorites.
        Unticking a show takes it off the list, but (as in Paragon TV) the list is only saved when a show is
        added too."""
        counts, titles = {}, []
        for item in self.library_items():
            if item.kind == EPISODES and item.showtitle:
                if item.showtitle not in counts:
                    titles.append(item.showtitle)
                    counts[item.showtitle] = 0
                counts[item.showtitle] += 1
        if not titles:
            yield ("ok", "Library", "No TV shows found in library")
            return
        titles.sort(key=natural_key)
        labels = ["%s (%d episodes)" % (title, counts[title]) for title in titles]
        preselect = [i for i, title in enumerate(titles) if title in self.shows]
        picked = yield ("multiselect", "Select Shows to Add to Favorites", labels, preselect)
        if picked is None:
            return
        for i, title in enumerate(titles):
            if i in preselect and i not in picked and title in self.shows:
                self.shows.remove(title)
        added = [titles[i] for i in picked if i not in preselect and titles[i] not in self.shows]
        self.shows += added
        if added:
            self.save()
            yield ("note", "Added %d shows to favorites" % len(added), "Paragon TV", 3.0)
            self.rescan()

    def upcoming(self):
        """viewUpcomingFavorites: the last scan's airings, soonest first; one picked offers a jump."""
        if not self.next_airing:
            yield ("ok", "Upcoming Shows", "No favorite shows found in the next 30 minutes")
            return
        now = self.clock()
        ordered = sorted(self.next_airing.items(), key=lambda kv: kv[1][1])
        labels = []
        for show, (number, start, end, title) in ordered:
            until = start - now
            name = self.tv.channels[number - 1].name if number <= self.tv.max_channels else "Unknown"
            if until > 60:
                when = "in %d min" % int(until / 60)
            elif until > 0:
                when = "Starting now"
            else:
                ago = int(abs(until) / 60)
                when = "Just started" if ago == 0 else "Started %d min ago" % ago
            labels.append("%s - Ch %d: %s (%s)" % (title, number, name, when))
        choice = yield ("select", "Upcoming Favorite Shows", labels)
        if choice >= 0:
            number = ordered[choice][1][0]
            if (yield ("yesno", "Jump to Channel", "Switch to channel %d now?" % number)):
                yield ("tune", number)
