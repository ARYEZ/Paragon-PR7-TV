"""Page 2, recently added: "NEWEST VIDEOS" and "PREVIOUSLY ADDED" (Overlay.fetchRecentlyAdded,
updateRecentlyAddedData, updateRecentlyAddedFeaturedItem, rotateRecentlyAddedFeaturedItem).

Paragon TV asked Kodi for its 10 newest movies and 10 newest episodes by date added, put them together newest
first and kept 10: the first five take turns as the featured one (poster, title, episode, plot), the other
five are listed. PR7-TV's library has no "date added", so it keeps one as Kodi's is by default: the file's
time when PR7-TV first saw it (channel99_added.json; each new file is looked at once). Episodes show their
show's poster, as Paragon TV's did.
"""

import datetime as _dt
import json
import logging
import os
import re

from ..engine.library import EPISODES, MOVIES

log = logging.getLogger("pr7tv.channel99.recent")

ADDED_FILE = "channel99_added.json"
YEAR = re.compile(r"[\(\[]?(19\d{2}|20\d{2})[\)\]]?")
POSTERS = ("poster.jpg", "poster.png", "folder.jpg", "folder.png")


def poster_in(folder, stem=None):
    names = list(POSTERS)
    if stem:
        names[2:2] = ["%s-poster.jpg" % stem, "%s-poster.png" % stem]
    for name in names:
        path = os.path.join(folder, name)
        if os.path.exists(path):
            return path
    return ""


def show_folder(local):
    folder = os.path.dirname(local)
    for show in (folder, os.path.dirname(folder)):
        if os.path.exists(os.path.join(show, "tvshow.nfo")):
            return show
    return os.path.dirname(folder) if "season" in os.path.basename(folder).lower() else folder


class Added:
    """When each file came into the library ("YYYY-MM-DD HH:MM:SS", Kodi's dateadded), kept in a file."""

    def __init__(self, data_dir, stat=os.stat):
        self.path = os.path.join(data_dir, ADDED_FILE)
        self.stat = stat
        try:
            with open(self.path, encoding="utf-8") as handle:
                self.known = json.load(handle)
            if not isinstance(self.known, dict):
                self.known = {}
        except (OSError, ValueError):
            self.known = {}

    def update(self, items, local_path):
        """Date every file not seen before; forget the ones gone. Saved when anything changed."""
        wanted = {item.file for item in items}
        changed = False
        for recorded in list(self.known):
            if recorded not in wanted:
                del self.known[recorded]
                changed = True
        for recorded in wanted:
            if recorded in self.known:
                continue
            local = local_path(recorded)
            if not local:
                continue
            try:
                info = self.stat(local)
            except OSError:
                continue
            when = max(info.st_mtime, getattr(info, "st_ctime", 0) or 0)
            self.known[recorded] = _dt.datetime.fromtimestamp(when).strftime("%Y-%m-%d %H:%M:%S")
            changed = True
        if changed:
            try:
                with open(self.path + ".tmp", "w", encoding="utf-8") as handle:
                    json.dump(self.known, handle)
                os.replace(self.path + ".tmp", self.path)
            except OSError as error:
                log.warning("couldn't keep %s: %s", self.path, error)
        return self.known


class RecentlyAdded:
    gate = "PTV.RecentlyAdded"
    seconds = 25
    rotate_first, rotate_every = 10.0, 5.0

    def __init__(self, data_dir, library_items, local_path, stat=os.stat):
        self.added = Added(data_dir, stat)
        self.library_items = library_items
        self.local_path = local_path

    def fetch(self):
        items = [item for item in self.library_items() if item.kind in (MOVIES, EPISODES)]
        dates = self.added.update(items, self.local_path)
        found = []
        for kind in (MOVIES, EPISODES):
            dated = [(dates[item.file], item) for item in items if item.kind == kind and item.file in dates]
            dated.sort(key=lambda pair: pair[0], reverse=True)
            for added, item in dated[:10]:
                found.append(self._row(item, added))
        found.sort(key=lambda row: row["dateadded"], reverse=True)
        return found[:10]

    def _row(self, item, added):
        local = self.local_path(item.file) or ""
        if item.kind == MOVIES:
            match = YEAR.search(os.path.basename(item.file))
            poster = poster_in(os.path.dirname(local), os.path.splitext(os.path.basename(local))[0]) if local else ""
            return {"type": "movie", "title": item.title, "year": match.group(1) if match else "",
                    "poster": poster, "dateadded": added, "playcount": item.playcount, "plot": item.plot}
        info = "S%02dE%02d" % (max(item.season, 0), max(item.episode, 0))
        return {"type": "episode", "title": item.showtitle, "episode_title": item.title, "episode_info": info,
                "poster": poster_in(show_folder(local)) if local else "", "dateadded": added,
                "playcount": item.playcount, "plot": item.plot}

    @staticmethod
    def featured(row):
        plot = row.get("plot") or ""
        if len(plot) > 300:
            plot = plot[:297] + "..."
        if row["type"] == "movie":
            subtitle, episode, kind = str(row.get("year", "")), "", "Movie"
        else:
            subtitle, kind = "", "TV Show"
            parts = [part for part in (row.get("episode_title"), row.get("episode_info")) if part]
            episode = "%s (%s)" % tuple(parts) if len(parts) == 2 else (parts[0] if parts else "")
        return {"PTV.Recent.Featured.Poster": row.get("poster", ""), "PTV.Recent.Featured.Title": row["title"],
                "PTV.Recent.Featured.Subtitle": subtitle, "PTV.Recent.Featured.EpisodeTitle": episode,
                "PTV.Recent.Featured.Type": kind, "PTV.Recent.Featured.Plot": plot,
                "PTV.Recent.Featured.Watched": str(row.get("playcount", 0) > 0)}

    def props(self, data):
        if not data:
            return {"PTV.Recent.Featured.Title": "No Recent Additions"}
        out = self.featured(data[0])
        for i in range(5):
            if 5 + i < len(data):
                row = data[5 + i]
                if row["type"] == "movie":
                    label = "%s (%s)" % (row["title"], row.get("year", ""))
                else:
                    label = "%s - %s" % (row["title"], row["episode_info"])
                out["PTV.Recent.List.%d" % (i + 1)] = label
                out["PTV.Recent.List.%d.Watched" % (i + 1)] = str(row.get("playcount", 0) > 0)
            else:
                out["PTV.Recent.List.%d" % (i + 1)] = ""
        return out

    def rotate(self, data, index):
        if not data:
            return {}, index
        index = (index + 1) % min(5, len(data))
        return self.featured(data[index]), index
