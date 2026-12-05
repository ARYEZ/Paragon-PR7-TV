#   Copyright (C) 2025 Aryez
#
#
# This file is part of Paragon TV.
#
# Paragon TV is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# Paragon TV is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Paragon TV.  If not, see <http://www.gnu.org/licenses/>.

import json
import os
from datetime import datetime

import xbmc
import xbmcvfs
# Kodi 19 moved these three from xbmc to xbmcvfs. This add-on targets
# Krypton, where they are still on xbmc and xbmcvfs has no such names -- so
# call sites written the Kodi 19 way raise AttributeError there. Named once
# here, they work on both, and the whole set is done at once rather than
# waiting for each to surface on the television in turn.
for _moved in ("translatePath", "makeLegalFilename", "validatePath"):
    if not hasattr(xbmcvfs, _moved) and hasattr(xbmc, _moved):
        setattr(xbmcvfs, _moved, getattr(xbmc, _moved))
del _moved
from Globals import CHANNELS_LOC, log


def _entry_path(entry):
    """The file path of a build entry ("info\nfilepath"), as history stores it."""
    parts = entry.split("\n")
    if len(parts) >= 2:
        return parts[1].strip()
    return entry


def _membership(seq):
    """A container answering `x in seq` exactly as seq itself would, faster.

    For a list of hashable items a set gives the same answer (both match on
    identity or ==, and equal strings hash equal) in O(1) instead of a scan.
    Anything else -- a non-list from a hand-edited file, unhashable items --
    is returned as-is so `in` keeps its own meaning.
    """
    if type(seq) is list:
        try:
            return set(seq)
        except TypeError:
            pass
    return seq


class EpisodeHistory:
    """
    Manages per-channel episode history to prevent repeats.
    Tracks episodes per show, resetting each show independently when exhausted.
    """

    def __init__(self, channel_number):
        self.channel_number = channel_number
        # Translate Kodi special:// paths to real filesystem paths
        self.history_dir = xbmcvfs.translatePath(os.path.join(CHANNELS_LOC, "history"))
        self.history_file = xbmcvfs.translatePath(
            os.path.join(self.history_dir, "channel_{}_history.json".format(channel_number))
        )
        self.data = {
            "channel": channel_number,
            "channel_name": "",
            "last_updated": "",
            "shows": {},
        }
        self.loaded = False

    def log(self, msg, level=xbmc.LOGDEBUG):
        log("EpisodeHistory (Ch{}): {}".format(self.channel_number, msg), level)

    def ensure_history_dir(self):
        """Create history directory if it doesn't exist"""
        if not xbmcvfs.exists(self.history_dir):
            try:
                xbmcvfs.mkdirs(self.history_dir)
                self.log("Created history directory: {}".format(self.history_dir), xbmc.LOGINFO)
            except Exception as e:
                self.log("Failed to create history directory: {}".format(str(e)), xbmc.LOGERROR)
                return False
        return True

    def load(self):
        """Load episode history from JSON file"""
        if self.loaded:
            return True

        if not self.ensure_history_dir():
            return False

        if not xbmcvfs.exists(self.history_file):
            self.log("No history file found, starting fresh")
            self.loaded = True
            return True

        try:
            with open(self.history_file, "r") as f:
                self.data = json.load(f)
            self.log("Loaded history: {} shows tracked".format(len(self.data.get("shows", {}))))
            self.loaded = True
            return True
        except Exception as e:
            self.log("Failed to load history: {}".format(str(e)), xbmc.LOGERROR)
            # Start fresh if load fails
            self.data = {
                "channel": self.channel_number,
                "channel_name": "",
                "last_updated": "",
                "shows": {},
            }
            self.loaded = True
            return False

    def save(self):
        """Save episode history to JSON file"""
        if not self.ensure_history_dir():
            return False

        self.data["last_updated"] = datetime.now().isoformat()

        try:
            with open(self.history_file, "w") as f:
                json.dump(self.data, f, indent=2)
            self.log("Saved history: {} shows tracked".format(len(self.data.get("shows", {}))))
            return True
        except Exception as e:
            self.log("Failed to save history: {}".format(str(e)), xbmc.LOGERROR)
            return False

    def set_channel_name(self, name):
        """Set the channel name in history data"""
        self.data["channel_name"] = name

    def get_played_episodes(self, show_name):
        """Get list of played episode file paths for a show"""
        if not self.loaded:
            self.load()

        shows = self.data.get("shows", {})
        if show_name not in shows:
            return []

        return shows[show_name].get("played_episodes", [])

    def get_available_episodes(self, show_name, all_episodes):
        """
        Get list of available (unplayed) episodes for a show.
        If all episodes are played, resets the show and returns all episodes.

        Args:
            show_name: Name of the show
            all_episodes: This show's build entries
                ("duration,show//episode//desc\nfilepath") or bare file paths

        Returns:
            The entries whose file path has not been played
        """
        if not self.loaded:
            self.load()

        # Update total_available to track maximum library size seen
        shows = self.data.get("shows", {})
        if show_name in shows:
            current_total = shows[show_name].get("total_available", 0)
            new_total = len(all_episodes)
            # Never decrease total, always track the maximum we've seen
            shows[show_name]["total_available"] = max(current_total, new_total)
            self.data["shows"] = shows

        # The played list holds file paths (what mark_episodes_played and
        # mark_watched store), while all_episodes are the build's full entries,
        # "duration,show//episode//desc\nfilepath". Comparing the two whole
        # never matched, so nothing was ever filtered and no show was ever
        # reset as exhausted. Compare each entry's file path, taken exactly
        # the way mark_episodes_played takes it; a bare path is used as is.
        played = _membership(self.get_played_episodes(show_name))
        available = [ep for ep in all_episodes if _entry_path(ep) not in played]

        # If exhausted, reset this show
        if len(available) == 0 and len(all_episodes) > 0:
            self.reset_show(show_name, len(all_episodes))
            available = all_episodes
            self.log(
                "{} EXHAUSTED - Reset to cycle {}".format(
                    show_name, self.get_cycle_count(show_name)
                ),
                xbmc.LOGINFO
            )

        return available

    def reset_show(self, show_name, total_available=0):
        """Reset play history for a specific show"""
        if not self.loaded:
            self.load()

        shows = self.data.get("shows", {})

        if show_name not in shows:
            shows[show_name] = {
                "played_episodes": [],
                "total_available": total_available,
                "current_cycle_start": datetime.now().isoformat(),
                "times_cycled": 0,
            }
        else:
            shows[show_name]["played_episodes"] = []
            shows[show_name]["current_cycle_start"] = datetime.now().isoformat()
            shows[show_name]["times_cycled"] = shows[show_name].get("times_cycled", 0) + 1
            shows[show_name]["total_available"] = total_available

        self.data["shows"] = shows

    def mark_episodes_played(self, episode_list, show_totals=None):
        """
        Mark episodes as played from distributed episode list.

        Args:
            episode_list: List of episode strings (format: "duration,show//episode//desc\nfilepath")
            show_totals: Optional dict mapping show names to total episode counts
        """
        if not self.loaded:
            self.load()

        if show_totals is None:
            show_totals = {}

        shows = self.data.get("shows", {})
        # Per-show set mirroring played_episodes for the duplicate check
        # below (that list only grows inside this loop, and every append is
        # mirrored), built the first time a show is seen.
        played_index = {}

        for episode_str in episode_list:
            try:
                # Parse episode string to extract show name and file path
                parts = episode_str.split("\n")
                if len(parts) >= 2:
                    filepath = parts[1].strip()
                    info_parts = parts[0].split(",", 1)

                    if len(info_parts) >= 2:
                        show_info = info_parts[1].split("//")
                        show_name = show_info[0] if show_info else "Unknown"

                        # Get total available episodes for this show
                        total_available = show_totals.get(show_name, 0)

                        # Initialize show if not exists
                        if show_name not in shows:
                            shows[show_name] = {
                                "played_episodes": [],
                                "total_available": total_available,
                                "current_cycle_start": datetime.now().isoformat(),
                                "times_cycled": 0,
                            }
                        else:
                            # Update total_available only if library has grown (never decrease)
                            current_total = shows[show_name].get("total_available", 0)
                            shows[show_name]["total_available"] = max(current_total, total_available)

                        # Add to played list if not already there
                        played_list = shows[show_name]["played_episodes"]
                        index = played_index.get(show_name)

                        if index is None or index[0] is not played_list:
                            index = (played_list, _membership(played_list))
                            played_index[show_name] = index

                        if filepath not in index[1]:
                            played_list.append(filepath)

                            if index[1] is not played_list:
                                index[1].add(filepath)

                        # Ensure total_available is at least the number we've played
                        # (handles case where we've seen more episodes over time than in any single rebuild)
                        played_count = len(shows[show_name]["played_episodes"])
                        if shows[show_name]["total_available"] < played_count:
                            shows[show_name]["total_available"] = played_count

            except Exception as e:
                self.log("Error parsing episode for history: {}".format(str(e)), xbmc.LOGWARNING)
                continue

        self.data["shows"] = shows

    def mark_watched(self, show_name, filepath, total_available=0):
        """Mark a single episode as genuinely watched.

        Used by watch-based tracking (the player, not the build). Adds one
        episode's filepath to its show's played list, creating the show entry
        if needed. The caller saves.
        """
        if not self.loaded:
            self.load()
        if not show_name or not filepath:
            return
        shows = self.data.get("shows", {})
        if show_name not in shows:
            shows[show_name] = {
                "played_episodes": [],
                "total_available": total_available,
                "current_cycle_start": datetime.now().isoformat(),
                "times_cycled": 0,
            }
        if filepath not in shows[show_name]["played_episodes"]:
            shows[show_name]["played_episodes"].append(filepath)
        played_count = len(shows[show_name]["played_episodes"])
        if shows[show_name].get("total_available", 0) < played_count:
            shows[show_name]["total_available"] = played_count
        self.data["shows"] = shows

    def get_cycle_count(self, show_name):
        """Get the number of times a show has been cycled"""
        if not self.loaded:
            self.load()

        shows = self.data.get("shows", {})
        if show_name not in shows:
            return 0

        return shows[show_name].get("times_cycled", 0)

    def get_stats(self):
        """Get statistics about the episode history"""
        if not self.loaded:
            self.load()

        shows = self.data.get("shows", {})
        total_shows = len(shows)
        total_played = sum(len(show.get("played_episodes", [])) for show in shows.values())

        return {
            "total_shows": total_shows,
            "total_played": total_played,
            "shows": shows,
        }

    def clear(self):
        """Clear all episode history for this channel"""
        self.data = {
            "channel": self.channel_number,
            "channel_name": self.data.get("channel_name", ""),
            "last_updated": datetime.now().isoformat(),
            "shows": {},
        }
        self.log("Cleared all episode history", xbmc.LOGINFO)

    @staticmethod
    def reset_all_channels():
        """Reset episode history for all channels (class method)"""
        # Translate Kodi special:// paths to real filesystem paths
        history_dir = xbmcvfs.translatePath(os.path.join(CHANNELS_LOC, "history"))

        if not os.path.exists(history_dir):
            log("EpisodeHistory: No history directory found")
            return 0

        count = 0
        try:
            for filename in os.listdir(history_dir):
                if filename.startswith("channel_") and filename.endswith("_history.json"):
                    filepath = os.path.join(history_dir, filename)
                    os.remove(filepath)
                    count += 1
                    log("EpisodeHistory: Deleted {}".format(filename))
        except Exception as e:
            log("EpisodeHistory: Error resetting all channels: {}".format(str(e)), xbmc.LOGERROR)

        log("EpisodeHistory: Reset {} channel histories".format(count), xbmc.LOGINFO)
        return count
