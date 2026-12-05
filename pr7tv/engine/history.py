"""Episode history: what each channel has played, so builds don't repeat it.

Ported from Paragon TV's EpisodeHistory.py, with the same file
(<data>/cache/history/channel_N_history.json) and the same contents, so a
box's history carries over:

    {"channel": N, "channel_name": "", "last_updated": "<iso time>",
     "shows": {"<show>": {"played_episodes": [<file>, ...],
                          "total_available": n,
                          "current_cycle_start": "<iso time>",
                          "times_cycled": n}}}

Each show is tracked on its own: when every one of a show's episodes has
played, that show starts a new cycle and the others carry on.
"""

import json
import logging
import os
from datetime import datetime

from .entries import group_of, path_of

log = logging.getLogger("pr7tv.history")


def _now():
    return datetime.now().isoformat()


class EpisodeHistory:
    def __init__(self, channel_number, history_dir, clock=_now):
        self.channel_number = channel_number
        self.history_dir = history_dir
        self.history_file = os.path.join(history_dir, "channel_{}_history.json".format(channel_number))
        self.clock = clock
        self.data = self._fresh()
        self.loaded = False

    def _fresh(self, name=""):
        return {"channel": self.channel_number, "channel_name": name, "last_updated": "", "shows": {}}

    def load(self):
        if self.loaded:
            return True
        self.loaded = True
        if not os.path.exists(self.history_file):
            return True
        try:
            with open(self.history_file, "r", encoding="utf-8") as handle:
                self.data = json.load(handle)
            return True
        except (OSError, ValueError) as error:
            log.error("channel %d: can't read %s (%s); starting fresh",
                      self.channel_number, self.history_file, error)
            self.data = self._fresh()
            return False

    def save(self):
        self.data["last_updated"] = self.clock()
        try:
            os.makedirs(self.history_dir, exist_ok=True)
            with open(self.history_file, "w", encoding="utf-8") as handle:
                json.dump(self.data, handle, indent=2)
            return True
        except OSError as error:
            log.error("channel %d: can't save %s (%s)", self.channel_number, self.history_file, error)
            return False

    def _shows(self):
        self.load()
        return self.data.setdefault("shows", {})

    def _new_show(self, total_available=0):
        return {"played_episodes": [], "total_available": total_available,
                "current_cycle_start": self.clock(), "times_cycled": 0}

    def played(self, show):
        return self._shows().get(show, {}).get("played_episodes", [])

    def cycle_count(self, show):
        return self._shows().get(show, {}).get("times_cycled", 0)

    def available(self, show, entries):
        """A show's entries that haven't played; all of them (a new cycle) once none are left."""
        shows = self._shows()
        if show in shows:
            shows[show]["total_available"] = max(shows[show].get("total_available", 0), len(entries))

        played = set(self.played(show))
        left = [entry for entry in entries if path_of(entry) not in played]

        if not left and entries:
            self.reset_show(show, len(entries))
            log.info("%s EXHAUSTED - reset to cycle %d", show, self.cycle_count(show))
            return list(entries)
        return left

    def reset_show(self, show, total_available=0):
        shows = self._shows()
        if show not in shows:
            shows[show] = self._new_show(total_available)
        else:
            shows[show]["played_episodes"] = []
            shows[show]["current_cycle_start"] = self.clock()
            shows[show]["times_cycled"] = shows[show].get("times_cycled", 0) + 1
            shows[show]["total_available"] = total_available

    def mark_played(self, entries, show_totals=None):
        """Every entry of a build as played (when history isn't watch-based)."""
        show_totals = show_totals or {}
        shows = self._shows()
        seen = {}

        for entry in entries:
            if len(entry.split("\n")) < 2:
                continue
            show = group_of(entry)
            if show is None:
                continue
            path = path_of(entry)
            total = show_totals.get(show, 0)

            if show not in shows:
                shows[show] = self._new_show(total)
            else:
                shows[show]["total_available"] = max(shows[show].get("total_available", 0), total)

            played = shows[show]["played_episodes"]
            known = seen.setdefault(show, set(played))
            if path not in known:
                played.append(path)
                known.add(path)

            if shows[show]["total_available"] < len(played):
                shows[show]["total_available"] = len(played)

    def mark_watched(self, show, path, total_available=0):
        """One episode as watched (watch-based history: the player calls this)."""
        if not show or not path:
            return
        shows = self._shows()
        if show not in shows:
            shows[show] = self._new_show(total_available)
        played = shows[show]["played_episodes"]
        if path not in played:
            played.append(path)
        if shows[show].get("total_available", 0) < len(played):
            shows[show]["total_available"] = len(played)
