"""Page 3, recommendations: "SPOTLIGHT" and "CATCH IT ON" (Overlay.fetchRandomRecommendations, _arrangeSpotlight,
getGenreArtwork, updateRecommendationsFeaturedItem), five items a minute each.

From the channels' playlists as they stand: everything airing between now (9 AM before nine) and midnight
that runs 11 minutes or more, bumpers left out, sorted into TV, movies and audio, genres left out as
excluded_recommendation_genres.json says; a pool of RecMovieCount movies, RecAudioCount audio and TV up to
RecTVCount (2 / 3 / 15), shuffled; the spotlight then takes an episode, audio, an episode, a movie and an
episode, ones it hasn't shown lately first. Posters from the item's folder (a season folder's parent), an
audio drama's plot from its NFO, the genre's picture from the logos.
"""

import datetime as _dt
import json
import logging
import os
import re
import time as _time
import xml.etree.ElementTree as ET

log = logging.getLogger("pr7tv.channel99.spotlight")

VIDEO_POSTERS = ("folder.jpg", "folder.png", "folder", "poster.jpg", "poster.png", "poster",
                 "cover.jpg", "cover.png", "cover")
AUDIO_POSTERS = ("poster.jpg", "poster.png", "poster", "album.jpg", "album.png", "folder.jpg", "folder.png",
                 "folder", "cover.jpg", "cover.png", "cover")
GENRE_FILES = {"Sci-Fi & Fantasy": "Science Fiction"}
MIN_SECONDS = 660
ORDER = ("episode", "audio", "episode", "movie", "episode")


def genre_of(name):
    """_recGenre."""
    if not name:
        return "General"
    if name.startswith("Music Genre - "):
        return name
    for delim in (" Movies", " TV", " - "):
        if delim in name:
            return name.split(delim)[0].strip()
    return "General"


def load_exclusions(data_dir):
    empty = {"tv": set(), "movie": set(), "audio": set()}
    try:
        with open(os.path.join(data_dir, "excluded_recommendation_genres.json"), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return empty
    if not isinstance(data, dict):
        return empty
    return {k: {(g or "").lower() for g in data.get(k, []) if g} for k in ("tv", "movie", "audio")}


def excluded(channel_name, kind, exclusions):
    genre = genre_of(channel_name)
    if kind == "audio":
        if genre.startswith("Music Genre - "):
            genre = genre[len("Music Genre - "):]
        return genre.strip().lower() in exclusions["audio"]
    return genre.strip().lower() in exclusions["tv" if kind == "tv" else "movie"]


def episode_title(item):
    """Channel.getItemEpisodeTitle: "1x01. Pilot" -> "Pilot"."""
    title = item.episodetitle
    if ". " in title:
        title = title.split(". ", 1)[1]
    return title


def read_nfo_plot(path):
    if not path:
        return ""
    nfo = os.path.splitext(path)[0] + ".nfo"
    try:
        root = ET.parse(nfo).getroot()
    except (OSError, ET.ParseError):
        return ""
    node = root.find(".//plot")
    if node is None or not node.text:
        node = root.find(".//outline")
    return node.text.strip() if node is not None and node.text else ""


def airtime_text(when, number):
    """formatAirtime: "TUESDAY - 7:30 PM - CHANNEL 12"."""
    try:
        day = _dt.datetime.fromtimestamp(when)
        return "%s - %s - CHANNEL %d" % (day.strftime("%A").upper(), day.strftime("%I:%M %p").lstrip("0"), number)
    except (ValueError, OverflowError, OSError):
        return "CHANNEL %d" % number


def airing(channels, now):
    """Everything airing from now (9 AM before nine) to 23:59:59 that runs 11 minutes or more:
    (channel number, channel, position, air time)."""
    today = _dt.datetime.fromtimestamp(now)
    start = today.replace(hour=9, minute=0, second=0, microsecond=0) if today.hour < 9 else today.replace(microsecond=0)
    end = today.replace(hour=23, minute=59, second=59, microsecond=0)
    start_at, end_at = _time.mktime(start.timetuple()), _time.mktime(end.timetuple())
    found = []
    for index, channel in enumerate(channels):
        if not channel or not channel.isValid or "bumper" in (channel.name or "").lower():
            continue
        items = channel.playlist.items()
        size = len(items)
        if not size:
            continue
        current = channel.playlistPosition % size
        pre = [0]
        for item in items:
            pre.append(pre[-1] + item.duration)
        started = channel.lastAccessTime - channel.showTimeOffset
        ahead = started - pre[current]
        behind = started + pre[size] - pre[current]
        for position in range(size):
            when = (ahead if position >= current else behind) + pre[position]
            if start_at <= when <= end_at and items[position].duration >= MIN_SECONDS:
                found.append((index + 1, channel, position, when))
    return found


class Spotlight:
    gate = "PTV.Recommendations"
    seconds = 300
    rotate_first, rotate_every = 60.0, 60.0

    def __init__(self, channels, data_dir, setting, local_path, logos_dir, icon, clock=_time.time, rng=None):
        import random
        self.channels = channels
        self.data_dir = data_dir
        self.setting = setting
        self.local_path = local_path
        self.logos_dir = logos_dir
        self.icon = icon
        self.clock = clock
        self.rng = rng or random.Random()
        self.posters = {}
        self.plots = {}
        self.shown = {}
        self.last = {}

    def _count(self, name, default):
        try:
            value = int(self.setting(name))
            return value if value >= 0 else default
        except (ValueError, TypeError):
            return default

    def _poster(self, recorded, audio):
        if recorded in self.posters:
            return self.posters[recorded]
        poster = ""
        local = self.local_path(recorded) if recorded else None
        if local and os.path.exists(local):
            folder = os.path.dirname(local)
            if not audio:
                name = os.path.basename(folder).lower()
                if "season" in name or name.startswith("s0") or name.startswith("s1"):
                    folder = os.path.dirname(folder)
            for candidate in (AUDIO_POSTERS if audio else VIDEO_POSTERS):
                path = os.path.join(folder, candidate)
                if os.path.exists(path):
                    poster = path
                    break
        self.posters[recorded] = poster
        return poster

    def fetch(self):
        rng = self.rng
        channels = self.channels()
        found = airing(channels, self.clock())
        if not found:
            return []
        exclusions = load_exclusions(self.data_dir)
        buckets = {"movie": [], "audio": [], "tv": []}
        for number, channel, position, when in found:
            item = channel.playlist.item(position)
            path = item.filename
            if path and "bumpers" in path.lower():
                continue
            kind = "movie"
            if path:
                lower = path.lower()
                if "/audio/" in lower or "\\audio\\" in lower:
                    kind = "audio"
                elif episode_title(item).strip():
                    kind = "tv"
            if excluded(channel.name, kind, exclusions):
                continue
            buckets[kind].append((number, channel, position, when))
        movies, audio, tv = (self._count("RecMovieCount", 2), self._count("RecAudioCount", 3),
                             self._count("RecTVCount", 15))
        total = movies + audio + tv
        picked_movies = rng.sample(buckets["movie"], min(movies, len(buckets["movie"])))
        picked_audio = rng.sample(buckets["audio"], min(audio, len(buckets["audio"])))
        selected = picked_movies + picked_audio
        slots = max(total - len(selected), 0)
        picked_tv = rng.sample(buckets["tv"], min(slots, len(buckets["tv"])))
        selected += picked_tv
        if len(selected) < total:
            rest = ([x for x in buckets["movie"] if x not in picked_movies] + [x for x in buckets["audio"] if
                    x not in picked_audio] + [x for x in buckets["tv"] if x not in picked_tv])
            fill = min(total - len(selected), len(rest))
            if fill > 0:
                selected += rng.sample(rest, fill)
        rng.shuffle(selected)
        return self.arrange([self._build(*entry) for entry in selected])

    def _build(self, number, channel, position, when):
        item = channel.playlist.item(position)
        title, episode, plot, path = item.title, episode_title(item), item.description, item.filename
        genre = genre_of(channel.name)
        audio = bool(path) and ("/audio/" in path.lower() or "\\audio\\" in path.lower())
        artist = album = ""
        if audio:
            folder = os.path.dirname(path)
            album, artist = os.path.basename(folder), os.path.basename(os.path.dirname(folder))
            if artist.upper() == "AUDIO":
                artist = "Unknown Artist"
            if path not in self.plots:
                self.plots[path] = read_nfo_plot(self.local_path(path))
            plot = self.plots[path] or plot
        poster = self._poster(path, audio)
        row = {"title": title, "poster": poster, "plot": plot, "genre": genre or "General",
               "channelNumber": number, "channelName": channel.name, "airtimeInfo": airtime_text(when, number)}
        is_tv = not audio and bool(episode.strip())
        if audio:
            row.update(type="audio", artist=artist, album=album,
                       audio_info=" - ".join(part for part in (artist, album) if part))
        elif is_tv:
            match = re.search(r"[Ss](\d+)[Ee](\d+)", episode) or re.search(r"(\d+)x(\d+)", episode)
            info = "S%sE%s" % (match.group(1).zfill(2), match.group(2).zfill(2)) if match else episode
            row.update(type="episode", episode_title=episode, episode_info=info)
        else:
            name = os.path.basename(path or "")
            match = re.search(r"[\(\[]?(19\d{2}|20\d{2})[\)\]]?", name)
            parts = name.split(" - ")
            row.update(type="movie", year=match.group(1) if match else "",
                       mpaa=parts[1].strip() if len(parts) >= 2 else "")
        return row

    @staticmethod
    def _key(row):
        return (row.get("type"), row.get("title", ""), row.get("channelNumber"), row.get("episode_info", ""),
                row.get("album", ""), row.get("year", ""))

    def arrange(self, rows):
        """_arrangeSpotlight: the first five an episode, audio, an episode, a movie, an episode; unshown first."""
        by_type = {"episode": [], "audio": [], "movie": []}
        other = []
        for row in rows:
            by_type.get(row.get("type"), other).append(row)
        for bucket in by_type.values():
            self.rng.shuffle(bucket)
        self.rng.shuffle(other)

        def draw(kind):
            bucket = by_type.get(kind)
            if not bucket:
                return None
            seen = self.shown.setdefault(kind, set())
            fresh = [row for row in bucket if self._key(row) not in seen]
            if not fresh:
                seen.clear()
                fresh = [row for row in bucket if self._key(row) != self.last.get(kind)] or list(bucket)
            pick = fresh[0]
            bucket.remove(pick)
            seen.add(self._key(pick))
            self.last[kind] = self._key(pick)
            return pick

        spotlight = [pick for pick in (draw(kind) for kind in ORDER) if pick]
        remaining = by_type["episode"] + by_type["audio"] + by_type["movie"] + other
        remaining.sort(key=lambda row: 0 if self._key(row) not in self.shown.get(row.get("type", "other"), set())
                       else 1)
        while len(spotlight) < 5 and remaining:
            pick = remaining.pop(0)
            spotlight.append(pick)
            self.shown.setdefault(pick.get("type", "other"), set()).add(self._key(pick))
        for seen in self.shown.values():
            if len(seen) > 200:
                seen.clear()
        return spotlight + remaining

    def genre_artwork(self, genre, row):
        """getGenreArtwork."""
        if genre.startswith("Music Genre - "):
            path = os.path.join(self.logos_dir, genre + ".png")
            return path if os.path.exists(path) else ""
        kind = "TV" if row.get("type") == "episode" else "Movies"
        for name in ("%s %s.png" % (GENRE_FILES.get(genre, genre), kind), "%s.png" % genre):
            path = os.path.join(self.logos_dir, name)
            if os.path.exists(path):
                return path
        return self.icon

    def featured(self, row):
        kind = row["type"]
        out = {"PTV.Recommendations.Featured.Poster": row.get("poster", ""),
               "PTV.Recommendations.Featured.Title": row.get("title", ""),
               "PTV.Recommendations.Featured.Plot": row.get("plot", "")}
        if kind == "audio":
            out.update({"PTV.Recommendations.Featured.Subtitle": row.get("audio_info", ""),
                        "PTV.Recommendations.Featured.EpisodeTitle": "",
                        "PTV.Recommendations.Featured.Type": "Audio Track", "PTV.Recommendations.Featured.MPAA": ""})
        elif kind == "movie":
            out.update({"PTV.Recommendations.Featured.Subtitle": str(row.get("year", "")),
                        "PTV.Recommendations.Featured.EpisodeTitle": "", "PTV.Recommendations.Featured.Type": "Movie",
                        "PTV.Recommendations.Featured.MPAA": row.get("mpaa", "")})
        else:
            out.update({"PTV.Recommendations.Featured.Subtitle": row.get("episode_info", ""),
                        "PTV.Recommendations.Featured.EpisodeTitle": row.get("episode_title", ""),
                        "PTV.Recommendations.Featured.Type": "TV Show", "PTV.Recommendations.Featured.MPAA": ""})
        genre = row.get("genre", "")
        out["PTV.Recommendations.GenreArtwork"] = self.genre_artwork(genre, row) if genre else ""
        out["PTV.Recommendations.AirtimeInfo"] = row.get("airtimeInfo", "")
        return out

    def props(self, data):
        if not data:
            return {"PTV.Recommendations.Featured.Title": "No Unwatched Content",
                    "PTV.Recommendations.Featured.Subtitle": "Everything is watched!"}
        return self.featured(data[0])

    def rotate(self, data, index):
        if not data:
            return {}, index
        index = (index + 1) % min(5, len(data))
        return self.featured(data[index]), index
