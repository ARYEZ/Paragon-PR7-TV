"""Playback: the sidebar's "Playback" (Paragon TV: ActivateWindow(videoosd)) and Kodi's two playback settings
pages behind it, with the settings the owner uses (no Qt).

- **The panel** (skin.paragon VideoOSD.xml, default style: VideoOSDStyleDefault): SETTINGS1 BG.png, "playback
  settings" and two buttons, Video and Audio (grouplist 1000 at (115, 270), the Video button focused on
  opening: <onload>SetFocus(1000)</onload>). Back closes it. Its transport buttons (top right) and plot are
  left out: the owner doesn't use them.
- **The pages** (Kodi's CGUIDialogVideoSettings / CGUIDialogAudioSubtitleSettings in skin.paragon's
  DialogSettings.xml): the heading, the settings in a 148-high grouplist at (44, 279) that scrolls to keep
  the focused one in view, and Close (button 29, Kodi's string 15067; OK and the custom button hidden).
  Only the owner's settings, in Kodi's order: Video settings: Zoom amount, Set as default for all media.
  Audio and subtitle settings: Volume amplification, Audio offset, Audio stream, Allow passthrough, Enable
  subtitles, Set as default for all media. Zoom amount and Audio offset open Kodi's slider pop-up
  (DialogSlider.xml: the skin has it, so Kodi uses it; the page hides meanwhile); Volume amplification is
  slid in place (Left / Right); Audio stream opens a select dialog; the two toggles flip on Select.
  Up / Down go round the settings (the grouplist's <onup> / <ondown> are itself); Left / Right (but on
  the slider) go to Close (<onleft> / <onright> 10000), and Up from Close comes back. Values as Kodi formats them: "%2.2f" (zoom), "%2.1f dB", "0.000s" / "Delayed by:
  0.025s" / "Ahead by: 0.025s"; audio streams "<language> - <name> (1/2)", "None" without any.
- **Keeping them** (Kodi's video database and CMediaSettings): a file's settings are remembered for that file
  (when another file starts, if they differ from the defaults) and come back when it plays again; "Set as
  default for all media" (after a yes / no) forgets every file's and makes the current ones the defaults
  (but the audio stream). Allow passthrough is Kodi's global setting. Kept in DATA/video_settings.json.
"""

import json
import math
import os

DEFAULTS = {"zoom": 1.0, "amplification": 0.0, "audio_delay": 0.0, "audio_stream": -1, "subtitles": True}
DELAY_RANGE = 10.0             # Kodi's videoaudiodelayrange
LANGUAGES = {"eng": "English", "en": "English", "spa": "Spanish", "es": "Spanish", "fre": "French",
             "fra": "French", "fr": "French", "ger": "German", "deu": "German", "de": "German", "ita": "Italian",
             "it": "Italian", "jpn": "Japanese", "ja": "Japanese", "por": "Portuguese", "pt": "Portuguese",
             "rus": "Russian", "ru": "Russian", "chi": "Chinese", "zho": "Chinese", "zh": "Chinese",
             "kor": "Korean", "ko": "Korean", "dut": "Dutch", "nld": "Dutch", "nl": "Dutch", "swe": "Swedish",
             "sv": "Swedish", "nor": "Norwegian", "no": "Norwegian", "dan": "Danish", "da": "Danish",
             "fin": "Finnish", "fi": "Finnish", "pol": "Polish", "pl": "Polish", "hin": "Hindi", "hi": "Hindi",
             "ara": "Arabic", "ar": "Arabic", "heb": "Hebrew", "he": "Hebrew", "tur": "Turkish", "tr": "Turkish"}

ROW_HEIGHT = {"popup": 50, "list": 50, "button": 50, "slider": 40, "toggle": 40}
LIST_HEIGHT = 148
ROW_GAP = 5                    # the grouplist's empty <itemgap/>: Kodi keeps its 5


def format_delay(value, interval=0.025):
    if abs(value) < 0.5 * interval:
        return "%2.3fs" % 0.0
    if value < 0:
        return "Delayed by: %2.3fs" % abs(value)
    return "Ahead by: %2.3fs" % value


def stream_label(language, name, index, count):
    language = LANGUAGES.get((language or "").lower(), "Unknown")
    return ("%s - %s" % (language, name) if name else language) + " (%i/%i)" % (index + 1, count)


class Store:
    """DATA/video_settings.json: {"defaults": {...}, "files": {file: {...}}, "passthrough": bool}."""

    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, "video_settings.json")
        try:
            with open(self.path) as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            data = {}
        self.defaults = dict(DEFAULTS, **data.get("defaults", {}))
        self.files = data.get("files", {})
        self.passthrough = bool(data.get("passthrough", False))

    def save(self):
        try:
            with open(self.path, "w") as handle:
                json.dump({"defaults": self.defaults, "files": self.files, "passthrough": self.passthrough}, handle)
        except OSError:
            pass

    def for_file(self, path):
        return dict(self.defaults, **self.files.get(path, {}))

    def remember(self, path, settings):
        """CSaveFileStateJob: a file's settings, if they differ from the defaults."""
        if not path:
            return
        if settings != self.defaults:
            self.files[path] = dict(settings)
        else:
            self.files.pop(path, None)
        self.save()

    def make_default(self, settings):
        self.files = {}
        self.defaults = dict(settings, audio_stream=-1)
        self.save()


class Page:
    """One of Kodi's settings pages: rows, the focus (a row or Close) and the list's scroll."""

    def __init__(self, kind, heading, rows):
        self.kind = kind
        self.heading = heading
        self.rows = rows               # [{"id", "type", "label", "value", "enabled"}]
        self.focus = 0                 # a row's index, or "close"
        self.last_row = 0
        self.scroll = 0
        self.open = True

    def _tops(self):
        tops, y = [], 0
        for row in self.rows:
            tops.append(y)
            y += ROW_HEIGHT[row["type"]] + ROW_GAP
        return tops

    def _in_view(self):
        top = self._tops()[self.focus]
        bottom = top + ROW_HEIGHT[self.rows[self.focus]["type"]]
        if top < self.scroll:
            self.scroll = top
        elif bottom > self.scroll + LIST_HEIGHT:
            self.scroll = bottom - LIST_HEIGHT

    def _move(self, step):
        n = len(self.rows)
        index = self.focus
        for _ in range(n):
            index = (index + step) % n
            if self.rows[index]["enabled"]:
                break
        self.focus = self.last_row = index
        self._in_view()

    def up(self):
        if self.focus == "close":
            self.focus = self.last_row
        else:
            self._move(-1)

    def down(self):
        if self.focus != "close":
            self._move(1)

    def focused_row(self):
        return None if self.focus == "close" else self.rows[self.focus]

    def to_close(self):
        self.focus = "close"

    def view(self):
        tops = self._tops()
        return {"open": self.open, "heading": self.heading, "scroll": self.scroll, "focus": self.focus,
                "rows": [dict(row, top=tops[i]) for i, row in enumerate(self.rows)]}


class SliderPopup:
    """Kodi's DialogSlider: the setting's name, a slider and its value; Left / Right slide it (applied at
    once), Select or Back close it."""
    close_seconds = 0.35

    def __init__(self, setting, label, value, minimum, step, maximum, formatter):
        self.setting, self.label = setting, label
        self.value, self.minimum, self.step, self.maximum = value, minimum, step, maximum
        self.formatter = formatter
        self.open = True

    def slide(self, steps):
        value = self.value + steps * self.step
        self.value = round(min(max(value, self.minimum), self.maximum), 6)

    def view(self):
        span = self.maximum - self.minimum
        return {"open": self.open, "label": self.label, "text": self.formatter(self.value),
                "fraction": (self.value - self.minimum) / span if span else 0}


class Playback:
    """The panel, the page on it and the pop-up on that; `settings` are what's in force for the playing file."""

    def __init__(self, store):
        self.store = store
        self.open = False
        self.focus = "video"           # the panel's Video / Audio button
        self.page = None
        self.popup = None
        self.file = None
        self.settings = dict(store.defaults)

    # -- the playing file's settings --------------------------------------------------------------

    def file_started(self, path):
        """Another file plays: the last one's settings remembered, this one's (or the defaults) in force."""
        if self.file is not None and path != self.file:
            self.store.remember(self.file, self.settings)
        self.file = path
        self.settings = self.store.for_file(path)
        return self.settings

    # -- the panel ---------------------------------------------------------------------------------

    def show(self):
        self.open, self.focus, self.page, self.popup = True, "video", None, None

    def close(self):
        self.open, self.page, self.popup = False, None, None

    def video_page(self):
        s = self.settings
        rows = [{"id": "zoom", "type": "popup", "label": "Zoom amount", "value": "%2.2f" % s["zoom"], "enabled": True},
                {"id": "default", "type": "button", "label": "Set as default for all media", "value": "", "enabled": True}]
        return Page("video", "Video settings", rows)

    def audio_page(self, streams, passthrough_playing):
        """streams: [(language, name)] of the playing file's audio."""
        s = self.settings
        volume_on = not self.store.passthrough or not passthrough_playing
        current = max(s["audio_stream"], 0) if streams else -1
        stream_text = stream_label(streams[current][0], streams[current][1], current, len(streams)) if streams else "None"
        rows = [{"id": "amplification", "type": "slider", "label": "Volume amplification",
                 "value": "%2.1f dB" % s["amplification"], "fraction": s["amplification"] / 60.0, "enabled": volume_on},
                {"id": "audio_delay", "type": "popup", "label": "Audio offset", "value": format_delay(s["audio_delay"]),
                 "enabled": True},
                {"id": "audio_stream", "type": "list", "label": "Audio stream", "value": stream_text, "enabled": True},
                {"id": "passthrough", "type": "toggle", "label": "Allow passthrough", "value": self.store.passthrough,
                 "enabled": True},
                {"id": "subtitles", "type": "toggle", "label": "Enable subtitles", "value": s["subtitles"], "enabled": True},
                {"id": "default", "type": "button", "label": "Set as default for all media", "value": "", "enabled": True}]
        page = Page("audio", "Audio and subtitle settings", rows)
        if not volume_on:
            page.focus = page.last_row = 1
        return page

    def popup_for(self, setting):
        s = self.settings
        if setting == "zoom":
            return SliderPopup("zoom", "Zoom amount", s["zoom"], 0.5, 0.01, 2.0, lambda v: "%2.2f" % v)
        return SliderPopup("audio_delay", "Audio offset", s["audio_delay"], -DELAY_RANGE, 0.025, DELAY_RANGE, format_delay)

    def amplify(self, steps):
        self.settings["amplification"] = min(max(self.settings["amplification"] + steps * 1.0, 0.0), 60.0)


def mpv_zoom(zoom):
    """Kodi's custom zoom (1.0 = the picture as it fits) as mpv's video-zoom (a power of two)."""
    return math.log2(zoom) if zoom > 0 else 0.0
