"""A show's seasons and episodes: Paragon TV's EpisodeBrowserWindow (no Qt).

A speed dial show slot (Direct Jump, or "Play Show" in its menu) opens SeasonBrowserWindow
(script.paragontv.SeasonBrowserWindow.xml): the show's title, its landscape picture on the right and its
seasons ("Season 3", "(13 episodes)"; season 0 is "Specials"). Select on a season opens EpisodeListWindow
(script.paragontv.EpisodeListWindow.xml) over it: "<show> - Season 3", the episodes ("01. PILOT", the year it
first aired), and the focused episode's thumbnail and plot on the right. Select on an episode closes both
and hands its file to the overlay (Paragon TV's preemptChannelWithShow: "Special Programming"); Back
closes the window on top. Both lists move as Kodi's (KodiList): three rows to a page (250 high, rows of 80),
wrapping.

Where the answers come from: Paragon TV asked Kodi's library (VideoLibrary.GetSeasons / GetEpisodes for the
show's id, GetTVShows by title for its art). Here: the library's episodes of the show (by title, which is
what the speed dial saved alongside the id; the ids PR7-TV gives shows aren't Kodi's), seasons in order with
their episode counts, episodes by number. Pictures are Kodi's local art: the show folder's landscape, else
fanart (the season window's priority), an episode's "<file>-thumb.jpg" (Kodi also makes thumbnails from the
video itself, which PR7-TV doesn't). With no picture the windows' fallback (DefaultVideo.png) isn't in the
skin or the add-on, so nothing is drawn, as on the boxes; nor is the episodes' quality icon (the skin has no
media/logos/bluray.png).
"""

import os

from ..engine.library import EPISODES
from .select import KodiList

ROWS = KodiList.page(250, 80)


def show_episodes(library_items, title):
    """The library's episodes of a show (Kodi's title "is" filter: whatever the case)."""
    wanted = title.strip().lower()
    return [item for item in library_items if item.kind == EPISODES and item.showtitle.strip().lower() == wanted]


def show_folder(local_file):
    folder = os.path.dirname(local_file)
    for candidate in (folder, os.path.dirname(folder)):
        if os.path.exists(os.path.join(candidate, "tvshow.nfo")):
            return candidate
    return folder


def first_file(folder, names):
    for name in names:
        path = os.path.join(folder, name)
        if os.path.exists(path):
            return path
    return ""


def season_label(number):
    return "Specials" if number == 0 else "Season %d" % number


class EpisodeBrowser:
    def __init__(self, show_info, library_items, local_path=lambda recorded: None):
        """show_info: the speed dial's {"title", "path", "channel"}; local_path(recorded) -> file here."""
        self.title = show_info.get("title", "Unknown Show") if isinstance(show_info, dict) else str(show_info)
        self.local_path = local_path
        self.episodes = show_episodes(library_items, self.title)
        counts = {}
        for item in self.episodes:
            counts[item.season] = counts.get(item.season, 0) + 1
        self.seasons = sorted(counts.items())
        self.season_list = KodiList(len(self.seasons), ROWS)
        self.landscape = self._landscape()
        self.season = None              # the season whose episodes are up, or None
        self.season_episodes = []
        self.episode_list = None
        self.open = True

    def _landscape(self):
        for item in self.episodes:
            local = self.local_path(item.file)
            if local:
                folder = show_folder(local)
                return first_file(folder, ("landscape.jpg", "landscape.png", "fanart.jpg", "fanart.png"))
        return ""

    def thumbnail(self, item):
        local = self.local_path(item.file)
        if not local:
            return ""
        stem = os.path.splitext(local)[0]
        return first_file(os.path.dirname(local), [os.path.basename(stem) + suffix
                                                   for suffix in ("-thumb.jpg", "-thumb.png", ".tbn")])

    # -- keys ------------------------------------------------------------------------------

    def _list(self):
        return self.episode_list if self.season is not None else self.season_list

    def up(self):
        self._list().up()

    def down(self):
        self._list().down()

    def select(self):
        """Select: a season opens its episodes; an episode closes everything and is returned (its file)."""
        if self.season is None:
            if not self.seasons:
                return None
            self.season = self.seasons[self.season_list.selected][0]
            self.season_episodes = sorted((item for item in self.episodes if item.season == self.season),
                                          key=lambda item: item.episode)
            self.episode_list = KodiList(len(self.season_episodes), ROWS)
            return None
        if not self.season_episodes:
            return None
        chosen = self.season_episodes[self.episode_list.selected]
        if not chosen.file:
            return None
        self.open = False
        return chosen.file

    def back(self):
        """Back: the episode window closes (to the seasons), or the season window (the end)."""
        if self.season is not None:
            self.season, self.episode_list = None, None
        else:
            self.open = False

    # -- what to draw ------------------------------------------------------------------------

    def view(self):
        view = {"open": self.open, "window": "seasons" if self.season is None else "episodes",
                "title": self.title, "landscape": self.landscape,
                "seasons": [{"label": season_label(number), "label2": "(%d episodes)" % count}
                            for number, count in self.seasons],
                "season_cursor": self.season_list.cursor, "season_offset": self.season_list.offset}
        if self.season is not None:
            rows = []
            for item in self.season_episodes:
                name = (item.title or "Unknown Episode").upper()
                rows.append({"label": "%02d. %s" % (item.episode, name) if item.episode > 0 else name,
                             "year": item.aired.split("-")[0] if item.aired else ""})
            focused = self.season_episodes[self.episode_list.selected] if self.season_episodes else None
            view.update({"heading": "%s - %s" % (self.title, season_label(self.season)) if self.title
                         else season_label(self.season),
                         "episodes": rows, "episode_cursor": self.episode_list.cursor,
                         "episode_offset": self.episode_list.offset,
                         "thumb": self.thumbnail(focused) if focused else "",
                         "plot": focused.plot if focused else ""})
        return view
