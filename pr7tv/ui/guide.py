"""The guide (EPG): five channels by an hour and a half, what's on and what's next. No Qt here.

Ported from Paragon TV's EPGWindow (setChannelButtons, setButtons,
buildMusicBlocks, GoUp / GoDown / GoLeft / GoRight, setProperButton,
findButtonAtTime, setShowInfo and its slow half, getShowArtwork,
getMovieTagline, selectShow, determinePlaylistPosAtTime, clean_display_text)
and its window, script.paragontv.EPG.xml. Positions are Paragon TV's pixels in
1920x1080: a cell's start and end times are read back from its x and width,
as Paragon TV did, so moving about lands on the same cells.

- The middle row is the channel you're on; the grid starts on the half hour.
- Each row is worked out from where its channel is now (the tuned channel from
  the player); a paused channel is one cell; a music channel is 3-hour blocks
  named by its tagline (Channel_N_tagline, else its name).
- Select tunes to a show that's on now; a later one gets "Tune in at ... for ...".
"""

import datetime
import html
import os
import re
import time as _time
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from .state import ascii_name

ROWS = 5
WINDOW = 5400                       # 90 minutes across
ROW_X, ROW_W, ROW_H = 305, 1800, 80
ROW_Y = (277, 359, 444, 529, 614)
TIME_BAR = (388, 197, 32, 580)
MUSIC_BLOCK = 10800

VIDEO_EXCLUDE_KEYWORDS = ("documentary", "performance", "concert", "tv", "video", "visual", "show", "series",
                          "movie", "movies", "film", "films", "cinema")
MUSIC_KEYWORDS = ("music", "radio", "genre", "eighties", "nineties", "seventies", "rock", "pop", "jazz", "blues",
                  "metal", "country", "classical", "dance", "electronic", "hip hop", "r&b", "soul", "disco")
ARTWORK = ("landscape.jpg", "landscape.png", "fanart.jpg", "fanart.png", "backdrop.jpg", "backdrop.png",
           "background.jpg", "background.png", "art.jpg", "art.png")

_PUNCT = {u"–": "-", u"—": "--", u"−": "-", u"‘": "'", u"’": "'", u"‚": "'",
          u"‛": "'", u"“": '"', u"”": '"', u"„": '"', u"‟": '"', u"′": "'",
          u"″": '"', u"‹": "'", u"›": "'", u"«": '"', u"»": '"', u"…": "...",
          u"•": "*", u" ": " ", u"°": " degrees", u"×": "x", u"÷": "/"}


def clean_display_text(text):
    """Paragon TV's EPG text scrub: mojibake repaired, entities decoded, punctuation and accents to ASCII."""
    if not text:
        return text
    try:
        if isinstance(text, bytes):
            text = text.decode("utf-8", "ignore")
        if any(m in text for m in (u"Ã", u"Â", u"â€")):
            for codec in ("cp1252", "latin-1"):
                try:
                    text = text.encode(codec).decode("utf-8")
                    break
                except (UnicodeEncodeError, UnicodeDecodeError, LookupError):
                    continue
        try:
            text = html.unescape(text)
        except Exception:
            pass
        for ch, rep in _PUNCT.items():
            text = text.replace(ch, rep)
        text = unicodedata.normalize("NFKD", text)
        out = []
        for ch in text:
            o = ord(ch)
            if o in (9, 10, 13):
                out.append(" ")
            elif 32 <= o < 127:
                out.append(ch)
            elif unicodedata.combining(ch):
                continue
            else:
                out.append(" ")
        return re.sub(r"\s+", " ", "".join(out)).strip()
    except Exception:
        return text


def tune_in_note(result):
    """Select's ("later", message, art) as Kodi's notification: heading "Paragon TV", the message, the
    picture ("" when its file isn't there: Kodi drew nothing)."""
    _, message, art = result
    return {"heading": "Paragon TV", "message": message, "image": art if art and os.path.exists(art) else ""}


@dataclass
class Cell:
    x: int
    width: int
    label: str


class Guide:
    def __init__(self, tv, config, logos_dir, clock=_time.time, local_path=lambda path: path,
                 default_logo=""):
        """local_path(recorded file) -> a path on this machine to look for art and NFOs beside it."""
        self.tv = tv
        self.config = config
        self.logos_dir = logos_dir
        self.clock = clock
        self.local_path = local_path
        self.default_logo = default_logo
        self.clock_mode = config.get("ClockMode")
        self.show_logos = config.get("ShowEpgLogo") == "true"
        self.hide_short = config.get("HideClips") == "true"
        clip_lengths = [15, 30, 60, 90, 120, 180, 240, 300, 360]
        try:
            self.short_length = clip_lengths[int(config.get("ClipLength"))]
        except (ValueError, IndexError):
            self.short_length = 0
        self.rows = [[] for _ in range(ROWS)]
        self.row_channels = [0] * ROWS
        self.focus_row = 0
        self.focus_index = 0
        self.focus_time = 0
        self.focus_end = 0
        self.shown_time = 0
        self.center = 0
        self.time_labels = ["", "", ""]
        self.date_label = ""
        self.time_bar_x = TIME_BAR[0]
        self.info = {"title": "", "line2": "", "plot": "", "art": ""}
        self.open = False
        self.last_select = clock()     # EPGWindow's lastActionTime: set when it was made, and on each Select

    # -- channels ---------------------------------------------------------------------------

    def fix(self, number, increasing=True):
        return self.tv.fix_channel(number, increasing)

    def channel(self, number):
        return self.tv.channels[number - 1]

    def is_music(self, number):
        name = self.channel(number).name
        if not name:
            return False
        lower = name.lower()
        if any(k in lower for k in VIDEO_EXCLUDE_KEYWORDS):
            return False
        if any(k in lower for k in MUSIC_KEYWORDS):
            return True
        # Paragon TV also asked for type 12 here, but read it from settings.xml,
        # where channel types never are: the check never matched. Kept as it ran.
        try:
            return int(self.config.settings.get("Channel_%d_type" % number, "")) == 12
        except ValueError:
            return False

    def tagline(self, number):
        text = self.config.get("Channel_%d_tagline" % number)
        if text and text.strip():
            return text.strip()
        return self.channel(number).name or "Music"

    def logo(self, number):
        path = os.path.join(self.logos_dir, ascii_name(self.channel(number).name) + "_c.png")
        return path if os.path.exists(path) else self.default_logo

    # -- time -------------------------------------------------------------------------------------

    @staticmethod
    def half_hour(when):
        n = datetime.datetime.fromtimestamp(when)
        n = n.replace(minute=30 if n.minute > 29 else 0, second=0, microsecond=0)
        return _time.mktime(n.timetuple())

    @staticmethod
    def three_hour_block(when):
        n = datetime.datetime.fromtimestamp(when)
        n = n.replace(hour=(n.hour // 3) * 3, minute=0, second=0, microsecond=0)
        return _time.mktime(n.timetuple())

    def clock_text(self, when):
        n = datetime.datetime.fromtimestamp(when)
        if self.clock_mode == "0":
            return n.strftime("%I:%M %p").lstrip("0").replace(" 0", " ")
        return n.strftime("%H:%M")

    def cell_times(self, row, index):
        cell = self.rows[row][index]
        start = self.shown_time + ((cell.x - ROW_X) / (ROW_W / float(WINDOW)))
        return start, start + (cell.width / (ROW_W / float(WINDOW)))

    # -- where a channel is at a time --------------------------------------------------------------

    def reference(self, number):
        """(item index, seconds into it, when) for a channel: the player's for the tuned one."""
        channel = self.channel(number)
        if number == self.tv.current and self.tv.player.is_playing() and self.tv.player.position() is not None:
            return self.tv.playing_index, self.tv.player.position(), self.clock()
        return channel.playlistPosition, channel.showTimeOffset, channel.lastAccessTime

    def position_at(self, when, number):
        number = self.fix(number)
        channel = self.channel(number)
        if channel.isPaused:
            return channel.playlistPosition
        position, into, ref = self.reference(number)
        ref -= into
        dur = channel.itemDuration
        while ref > when:
            position -= 1
            ref -= dur(position)
        while ref + dur(position) < when:
            ref += dur(position)
            position += 1
        size = channel.playlist.size()
        return position % size if size else position

    # -- the grid ------------------------------------------------------------------------------------

    def show(self, now=None):
        """Open the guide on the channel being watched, on what's on now. False (and closed) with
        nothing playing: Paragon TV's setButtons closed the guide then."""
        now = self.clock() if now is None else now
        if not self.tv.current or not self.tv.player.is_playing():
            self.open = False
            return False
        self.open = True
        self.set_channel_rows(now, self.tv.current)
        self.focus_index = -1
        for i in range(len(self.rows[2])):
            start, end = self.cell_times(2, i)
            if start <= now <= end:
                self.focus_index = i
                self.focus_time = int(now)
                self.focus_end = end
                break
        if self.focus_index == -1:
            self.focus_index = 0
            start, end = self.cell_times(2, 0)
            self.focus_time = int(start + 30)
            self.focus_end = end
        self.focus_row = 2
        self.set_show_info()
        return True

    def close(self):
        self.open = False

    def set_channel_rows(self, start, number):
        self.center = self.fix(number)
        first = self.fix(number - 1, False)
        first = self.fix(first - 1, False)
        start = self.half_hour(int(start))
        when = datetime.datetime.fromtimestamp(start)
        self.date_label = when.strftime("%A, %d %B %Y").lstrip("0").replace(" 0", " ")
        self.time_labels = [self.clock_text(start + 1800 * i) for i in range(3)]
        self.shown_time = start
        number = first
        for row in range(ROWS):
            self.row_channels[row] = number
            self.rows[row] = self.row_cells(start, number)
            number = self.fix(number + 1)
        now = self.clock()
        if start <= now < start + WINDOW:
            dif = int(start + WINDOW - now)
            self.time_bar_x = int((ROW_X + ROW_W - (TIME_BAR[2] / 2)) - (dif * (ROW_W / float(WINDOW))))
        elif now < start:
            self.time_bar_x = ROW_X
        else:
            self.time_bar_x = ROW_X + ROW_W - TIME_BAR[2]

    def row_cells(self, start, number):
        number = self.fix(number)
        channel = self.channel(number)
        scale = ROW_W / float(WINDOW)
        if channel.isPaused:
            item = channel.currentItem()
            return [Cell(ROW_X, ROW_W, (item.title if item else "") + " (paused)")]
        if self.is_music(number):
            return self.music_cells(start, number)

        position, into, ref = self.reference(number)
        ref -= into
        dur = channel.itemDuration
        while ref > start:
            position -= 1
            ref -= dur(position)
        while ref + dur(position) < start:
            ref += dur(position)
            position += 1

        cells = []
        end = start + WINDOW
        total = 0
        loops = 0
        while ref < end and loops < 1000:
            x = int(ROW_X + (total * scale))
            length = dur(position)
            skip = False
            if ref < start:
                length -= start - ref
                ref = start
                if length < 60 * 3:
                    skip = True
            if self.hide_short and not skip:
                if dur(position) < self.short_length:
                    skip = True
                    length = 0
                else:
                    if dur(position + 1) < 60:
                        length += dur(position + 1) / 2
                    if dur(position - 1) < 60:
                        length += dur(position - 1) / 2
            width = int(scale * length)
            if width < 30 and not skip:
                width = 30
                length = int(30.0 / scale)
            if width + x > ROW_X + ROW_W:
                width = ROW_X + ROW_W - x
            if not skip and width >= 30:
                item = channel.playlist.item(position)
                cells.append(Cell(x, width, clean_display_text(item.title if item else "")))
            total += length
            ref += length
            position += 1
            loops += 1

        if not cells:
            cells.append(Cell(ROW_X, ROW_W, clean_display_text(channel.name)))
        return cells

    def music_cells(self, start, number):
        scale = ROW_W / float(WINDOW)
        end = start + WINDOW
        label = clean_display_text(self.tagline(number))
        cells = []
        block = self.three_hour_block(start)
        guard = 0
        while block < end and guard < 100:
            guard += 1
            seg_start, seg_end = max(block, start), min(block + MUSIC_BLOCK, end)
            width = int((seg_end - seg_start) * scale)
            x = int(ROW_X + (seg_start - start) * scale)
            block += MUSIC_BLOCK
            if width < 30:
                continue
            if x + width > ROW_X + ROW_W:
                width = ROW_X + ROW_W - x
            cells.append(Cell(x, width, label))
        return cells

    def music_time(self, when):
        block = self.three_hour_block(when)
        now = self.clock()
        return now if block <= now < block + MUSIC_BLOCK else block

    # -- moving about --------------------------------------------------------------------------------

    def find_cell_at(self, row, when):
        for i in range(len(self.rows[row])):
            start, end = self.cell_times(row, i)
            if start <= when <= end:
                return i
        return -1

    def set_proper_cell(self, row, reset_focus_time=False):
        self.focus_row = row
        for i in range(len(self.rows[row])):
            start, end = self.cell_times(row, i)
            if start <= self.focus_time <= end:
                self.focus_index = i
                self.set_show_info()
                self.focus_end = end
                if reset_focus_time:
                    self.focus_time = start + 30
                return
        self.focus_index = 0
        start, end = self.cell_times(row, 0)
        self.focus_end = end
        if reset_focus_time:
            self.focus_time = start + 30
        self.set_show_info()

    def down(self):
        if self.focus_row == ROWS - 1:
            self.set_channel_rows(self.shown_time, self.fix(self.center + 1))
            self.focus_row = ROWS - 2
        self.set_proper_cell(self.focus_row + 1)

    def up(self):
        if self.focus_row == 0:
            self.set_channel_rows(self.shown_time, self.fix(self.center - 1, False))
            self.focus_row = 1
        self.set_proper_cell(self.focus_row - 1)

    def left(self):
        if self.focus_index == 0:
            start, _ = self.cell_times(self.focus_row, self.focus_index)
            self.set_channel_rows(self.shown_time - 1800, self.center)
            found = self.find_cell_at(self.focus_row, start + 30)
            self.focus_index = found - 1 if found - 1 >= 0 else 0
        else:
            self.focus_index -= 1
        start, end = self.cell_times(self.focus_row, self.focus_index)
        self.set_show_info()
        self.focus_end = end
        self.focus_time = start + 30

    def right(self):
        if self.focus_index == len(self.rows[self.focus_row]) - 1:
            start, _ = self.cell_times(self.focus_row, self.focus_index)
            self.set_channel_rows(self.shown_time + 1800, self.center)
            found = self.find_cell_at(self.focus_row, start + 30)
            last = len(self.rows[self.focus_row]) - 1
            self.focus_index = found + 1 if found + 1 <= last else last
        else:
            self.focus_index += 1
        start, end = self.cell_times(self.focus_row, self.focus_index)
        self.set_show_info()
        self.focus_end = end
        self.focus_time = start + 30

    # -- the focused show ---------------------------------------------------------------------------

    def focused(self):
        """(channel number, time at the middle of the focused cell)."""
        cell = self.rows[self.focus_row][self.focus_index]
        middle = self.shown_time + ((cell.x - ROW_X + cell.width / 2) / (ROW_W / float(WINDOW)))
        offset = self.focus_row - 2
        number = self.center
        while offset != 0:
            if offset > 0:
                number = self.fix(number + 1, True)
                offset -= 1
            else:
                number = self.fix(number - 1, False)
                offset += 1
        return number, middle

    def set_show_info(self):
        number, when = self.focused()
        music = self.is_music(number)
        if music:
            when = self.music_time(when)
        position = self.position_at(when, number)
        channel = self.channel(number)
        item = channel.playlist.item(position)
        title = item.title if item else ""
        info = {"title": clean_display_text(title), "line2": "", "plot": "", "art": ""}
        path = item.filename if item else ""
        if music:
            info["line2"], info["plot"] = self._music_lines(title, path, channel.name)
            plot = self.nfo_plot(path)
            if plot:
                info["plot"] = clean_display_text(plot)
        else:
            episode = item.shown_episode_title if item else ""
            if not episode or episode.strip() == "":
                tagline = self.movie_tagline(path) if path else None
                info["line2"] = clean_display_text(tagline if tagline else "Movie")
            else:
                info["line2"] = clean_display_text(episode)
            info["plot"] = clean_display_text(item.description if item else "")
        info["art"] = self.show_art(number, path)
        self.info = info

    @staticmethod
    def _music_lines(title, path, channel_name):
        if path:
            parts = os.path.splitext(os.path.basename(path))[0].split(" - ")
            if len(parts) >= 2:
                described = []
                for label, index in (("Album: ", 2), ("Genre: ", 3), ("Year: ", 4)):
                    if len(parts) > index and parts[index].strip():
                        described.append(label + parts[index].strip())
                return (clean_display_text(parts[0].strip()),
                        clean_display_text(" | ".join(described) if described else "Music"))
        artist = ""
        if title and " - " in title:
            first = title.split(" - ", 1)[0]
            if len(first) < 50:
                artist = first.strip()
        if not artist:
            artist = channel_name
            for prefix in ("Music Genre - ", "Music - ", "Genre - "):
                if artist.startswith(prefix):
                    artist = artist[len(prefix):]
                    break
        return clean_display_text(artist), "Music Channel"

    def _local(self, recorded):
        local = self.local_path(recorded) if recorded else None
        return local if local and os.path.exists(local) else None

    def show_art(self, number, recorded):
        local = self._local(recorded)
        if local:
            folder = os.path.dirname(local)
            name = os.path.basename(folder).lower()
            if name.startswith("season") or name.startswith("s0") or name.startswith("s1"):
                folder = os.path.dirname(folder)
            for art in ARTWORK:
                path = os.path.join(folder, art)
                if os.path.exists(path):
                    return path
        logo = os.path.join(self.logos_dir, ascii_name(self.channel(number).name) + ".png")
        return logo if os.path.exists(logo) else self.default_logo

    def movie_tagline(self, recorded):
        local = self.local_path(recorded) if recorded else None
        if not local:
            return None
        folder = os.path.dirname(local)
        name = os.path.splitext(os.path.basename(local))[0]
        for nfo in (os.path.join(folder, name + ".nfo"), os.path.join(folder, "movie.nfo")):
            if not os.path.exists(nfo):
                continue
            try:
                with open(nfo, "r", encoding="utf-8", errors="replace") as handle:
                    root = ET.fromstring(handle.read(1024 * 1024))
            except (OSError, ET.ParseError):
                continue
            tag = root.find("tagline")
            if tag is not None and tag.text:
                return tag.text.strip()
            outline = root.find("outline")
            if outline is not None and outline.text:
                text = outline.text.strip()
                return text[:97] + "..." if len(text) > 100 else text
        return None

    def nfo_plot(self, recorded):
        local = self.local_path(recorded) if recorded else None
        if not local:
            return ""
        nfo = os.path.splitext(local)[0] + ".nfo"
        if not os.path.exists(nfo):
            return ""
        try:
            with open(nfo, "r", encoding="utf-8", errors="replace") as handle:
                root = ET.fromstring(handle.read(1024 * 1024))
        except (OSError, ET.ParseError):
            return ""
        node = root.find(".//plot")
        if node is None or not node.text:
            node = root.find(".//outline")
        return node.text.strip() if node is not None and node.text else ""

    # -- select ---------------------------------------------------------------------------------------

    def select(self):
        """Select: ("tune", channel) for a show that's on now, ("later", message, art) for one that isn't,
        or None. A different show on the channel than it's showing moves the channel to it."""
        number, when = self.focused()
        if self.is_music(number):
            when = self.music_time(when)
        position = self.position_at(when, number)
        channel = self.channel(number)
        start, end = self.cell_times(self.focus_row, self.focus_index)
        now = self.clock()
        if not start <= now <= end:
            item = channel.playlist.item(position)
            title = item.title if item else ""
            when_text = datetime.datetime.fromtimestamp(start).strftime("%I:%M %p").lstrip("0")
            return ("later", "Tune in at %s for %s" % (when_text, title),
                    self.show_art(number, item.filename if item else ""))
        behind = now - channel.lastAccessTime
        at = channel.playlistPosition
        offset = channel.showTimeOffset
        while offset + behind > channel.itemDuration(at):
            behind -= channel.itemDuration(at) - offset
            size = channel.playlist.size()
            at = (at + 1) % size if size else at + 1
            offset = 0
        if number == self.tv.current and position == self.tv.playing_index:
            return None
        if at != position:
            channel.setShowPosition(position)
            channel.setShowTime(0)
            channel.setAccessTime(now)
        return ("tune", number)

    def press_select(self):
        """Select on the remote: (closed, result). Within 2 s of the last Select nothing happens and the
        guide stays open (Paragon TV's onAction); otherwise select() and the guide closes."""
        now = self.clock()
        if now - self.last_select < 2:
            return False, None
        result = self.select()
        self.close()
        self.last_select = self.clock()
        return True, result

    def view(self):
        """Everything the guide draws, as plain values. Pictures that don't exist are "" (Kodi drew
        nothing for them); `logo_set` is whether the logo was given a file at all, which hides the name."""
        def existing(path):
            return path if path and os.path.exists(path) else ""

        rows = []
        for row in range(ROWS):
            number = self.row_channels[row]
            logo = self.logo(number) if number and self.show_logos else ""
            rows.append({
                "number": number,
                "name": self.channel(number).name if number else "",
                "logo": existing(logo),
                "logo_set": bool(logo),
                "y": ROW_Y[row],
                "cells": [{"x": c.x, "width": c.width, "label": c.label,
                           "focused": row == self.focus_row and i == self.focus_index}
                          for i, c in enumerate(self.rows[row])],
            })
        now = self.clock()
        info = dict(self.info, art=existing(self.info["art"]))
        return {"open": self.open, "rows": rows, "times": self.time_labels, "time_bar_x": self.time_bar_x,
                "info": info, "clock": self.clock_text(now),
                "date": datetime.datetime.fromtimestamp(now).strftime("%A, %B %d, %Y").replace(" 0", " ")}
