"""Kodi 17's add-on settings dialog (Addon.OpenSettings / xbmcaddon.Addon().openSettings()) as skin.paragon draws it
(no Qt). Kodi's side is CGUIDialogAddonSettings (17.6); the skin's is 720p/DialogAddonSettings.xml.

The add-on's resources/settings.xml gives categories of settings; a label that is a number is the add-on's string
(its strings.po), "- " in front for a subsetting. Each setting is a control in the settings list, in order:

    bool            a radio button: Select toggles it ("true" / "false")
    enum / labelenum  a spin: Left / Right (and Select) step through values / lvalues ("|"); enum keeps the index,
                    labelenum the label. values="$HOURS": the 24 hours.
    slider          range="min,step,max" (or "min,max"), option int / float / percent: Left / Right step
    text / number / time / ipaddress / folder / file / date / select   a button showing the value: Select asks (Kodi's
                    keyboard here, as text: Kodi had its number pad and file browser), option="hidden" shows stars
    action          a button: Select runs its action ($CWD = the add-on's folder, $ID its id); option="close" closes
    lsep / sep      a heading / a line (the skin's line has no height)

visible / enable: "eq(-2,true)", "!eq(1,0)", "gt(...)", "lt(...)", joined with "+" (all) or "|" (any); the number
is how many controls up or down the one compared is, its value as the control shows it (a radio's true / false, a
spin's label for labelenum or its index, a button's text; a slider, line or heading has none). Re-checked after
every change. A condition that names no control is Kodi's own info expression: true here.

Moving: the categories (grouplist 9, on the left) switch what's shown as soon as one is moved onto; Right goes to
the settings (grouplist 2), Down past the last category to OK / Cancel / Defaults (grouplist 10001: buttons 10, 11,
12, Kodi's labels 186, 222, 409), Up from those back. In the settings Up / Down go round, Left goes back to the
categories (a spin or slider takes Left / Right itself). OK saves every setting and closes; Cancel and Back close
without saving; Defaults puts every setting back to its default (saved only with OK).
"""

import re
import xml.etree.ElementTree as ET

ROW = 40              # a control's height in the settings list (the skin's templates)
LSEP_ROW = 50         # a heading's
GAP = 2               # the grouplists' itemgap
LIST_HEIGHT = 303     # grouplist 2
SECTION_ROW = 45      # a category button
SECTION_HEIGHT = 185  # grouplist 9
BUTTONS = [(10, "OK", 165), (11, "Cancel", 185), (12, "Defaults", 205)]
BUTTON_KINDS = ("text", "ipaddress", "number", "video", "audio", "image", "folder", "executable", "file", "action",
                "date", "time", "select", "addon")


def kodi_markup(text):
    """Kodi's label markup as Qt's styled text: [COLOR yellow] / [COLOR FFRRGGBB]...[/COLOR], [B], [I], [CR]."""
    if "[" not in text:
        return text
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def colour(match):
        name = match.group(1)
        if re.fullmatch(r"[0-9a-fA-F]{8}", name):
            name = "#" + name[2:]
        return '<font color="%s">' % name

    text = re.sub(r"\[COLOR ([^\]]+)\]", colour, text, flags=re.I)
    for kodi, styled in (("[/COLOR]", "</font>"), ("[B]", "<b>"), ("[/B]", "</b>"), ("[I]", "<i>"),
                         ("[/I]", "</i>"), ("[CR]", "<br>")):
        text = re.sub(re.escape(kodi), styled, text, flags=re.I)
    return text


def read_strings(path):
    """{number: text} from a Kodi strings.po (msgctxt "#30000" / msgid "General")."""
    found = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return found
    for number, message in re.findall(r'msgctxt\s+"#(\d+)"\s*\nmsgid\s+"((?:[^"\\]|\\.)*)"', text):
        found[int(number)] = message.replace('\\"', '"').replace("\\n", "\n")
    return found


class Definition:
    """An add-on's settings.xml: [(category label, [setting attributes])], its strings applied to labels."""

    def __init__(self, path, strings=None):
        self.strings = strings or {}
        root = ET.parse(path).getroot()
        categories = root.findall("category") or [root]
        self.categories = []
        for category in categories:
            label = self.text(category.get("label")) or "General"           # Kodi's string 128
            self.categories.append((label, [dict(setting.attrib) for setting in category.findall("setting")]))

    def text(self, value, sub=False):
        if value is None:
            return ""
        prefix = "- " if sub else ""
        if value.isdigit():
            return prefix + self.strings.get(int(value), "")
        return prefix + value

    def defaults(self):
        """Every setting's default, as Kodi's SetDefaultSettings gives it."""
        found = {}
        for _label, settings in self.categories:
            for setting in settings:
                if setting.get("id"):
                    found[setting["id"]] = setting.get("default", "false" if setting.get("type") == "bool" else
                                                       "0" if setting.get("type") in ("slider", "enum") else "")
        return found


def _number(text, default=0.0):
    try:
        return float(text)
    except (TypeError, ValueError):
        return default


class AddonSettings:
    close_seconds = 0.2

    def __init__(self, name, definition, values):
        self.definition = definition
        self.heading = "Settings - %s" % name                  # $LOCALIZE[10004] - the add-on's name
        defaults = definition.defaults()
        self.values = {key: values.get(key, defaults.get(key, "")) for key in defaults}
        self.extra = {key: value for key, value in values.items() if key not in defaults}
        self.section = 0
        self.area = "sections"                                 # defaultcontrol 9
        self.focus = None                                      # the focused setting (its index in the category)
        self.button = 0
        self.offset = 0                                        # the settings list's scroll, in pixels
        self.sections_offset = 0                               # the categories'
        self.open = True
        self.saved = None                                      # {id: value} once OK

    # -- the settings -------------------------------------------------------------------------
    @property
    def settings(self):
        return self.definition.categories[self.section][1]

    def options(self, setting):
        """A spin's labels, as shown."""
        lvalues, values = setting.get("lvalues", ""), setting.get("values", "")
        if lvalues:
            return [self.definition.text(v) if v.isdigit() else v for v in lvalues.split("|") if v != ""]
        if values == "$HOURS":
            return ["%02d:00" % hour for hour in range(24)]
        return [v for v in values.split("|") if v != ""]

    def entries(self, setting):
        """What a spin's options save as: their indexes, or the numbers in entries="..."."""
        count = len(self.options(setting))
        given = [e for e in setting.get("entries", "").split("|") if e != ""]
        return [int(given[i]) if i < len(given) and given[i].lstrip("-").isdigit() else i for i in range(count)]

    def spin_index(self, setting):
        value = self.values.get(setting.get("id"), "")
        if setting.get("type") == "labelenum":
            options = self.options(setting)
            return options.index(value) if value in options else 0
        entries = self.entries(setting)
        number = int(_number(value))
        return entries.index(number) if number in entries else 0

    def shown(self, setting):
        """What the control shows as its value (and what a condition compares)."""
        kind = setting.get("type")
        key = setting.get("id")
        value = self.values.get(key, "") if key else setting.get("default", "")
        if kind == "bool":
            return "true" if value == "true" else "false"
        if kind in ("enum", "labelenum"):
            options = self.options(setting)
            if kind == "labelenum":
                return options[self.spin_index(setting)] if options else ""
            return str(self.entries(setting)[self.spin_index(setting)]) if options else "0"
        if kind in BUTTON_KINDS:
            if setting.get("option") == "hidden":
                return "*" * len(value)
            return value
        return ""

    def _slider(self, setting):
        parts = [_number(p) for p in setting.get("range", "").split(",") if p.strip()]
        low, step, high = 0.0, 1.0, 100.0
        if len(parts) > 1:
            low = parts[0]
            if len(parts) > 2:
                step, high = parts[1], parts[2]
            else:
                high = parts[1]
        return low, step, high, (setting.get("option") or "float").lower()

    def slider_text(self, setting):
        low, _step, _high, kind = self._slider(setting)
        value = _number(self.values.get(setting.get("id")), low)
        if kind == "int":
            return "%d" % round(value)
        if kind == "percent":
            return "%d%%" % round(value)
        return "%.2f" % value

    def condition(self, expression, index):
        """Kodi's GetCondition for the control at `index` in this category."""
        if not expression:
            return True
        settings = self.settings
        if "+" in expression:
            parts, result, every = expression.split("+"), True, True
        else:
            parts, result, every = expression.split("|"), False, False
        depends = False
        for part in parts:
            match = re.match(r"\s*(!?eq|gt|lt)\((-?\d+),([^)]*)\)", part.strip().lower())
            if not match:
                continue
            other = index + int(match.group(2))
            if not 0 <= other < len(settings):
                continue
            depends = True
            value, wanted, test = self.shown(settings[other]), match.group(3), match.group(1)
            if test == "eq":
                truth = value.lower() == wanted
            elif test == "!eq":
                truth = value.lower() != wanted
            elif test == "gt":
                truth = int(_number(value)) > int(_number(wanted))
            else:
                truth = int(_number(value)) < int(_number(wanted))
            result = (result and truth) if every else (result or truth)
        return result if depends else True

    def visible(self, index):
        return self.condition(self.settings[index].get("visible"), index)

    def enabled(self, index):
        return self.condition(self.settings[index].get("enable"), index)

    def focusable(self, index):
        setting = self.settings[index]
        return (setting.get("type") not in ("sep", "lsep", None) and self.visible(index) and self.enabled(index)
                and (setting.get("id") or setting.get("type") == "action"))

    # -- the list's layout --------------------------------------------------------------------
    def rows(self):
        """[(index, y)] of the visible controls, y from the list's top before scrolling."""
        found, y = [], 0
        for index, setting in enumerate(self.settings):
            kind = setting.get("type")
            if kind not in BUTTON_KINDS + ("bool", "enum", "labelenum", "slider", "lsep", "sep") or not self.visible(index):
                continue
            if kind in ("bool", "enum", "labelenum", "slider") and not setting.get("id"):
                continue
            found.append((index, y))
            y += (LSEP_ROW if kind == "lsep" else 0 if kind == "sep" else ROW) + GAP
        return found

    def _scroll_to(self):
        for index, y in self.rows():
            if index == self.focus:
                height = LSEP_ROW if self.settings[index].get("type") == "lsep" else ROW
                if y < self.offset:
                    self.offset = y
                elif y + height > self.offset + LIST_HEIGHT:
                    self.offset = y + height - LIST_HEIGHT

    def _focusables(self):
        return [index for index, _y in self.rows() if self.focusable(index)]

    def _enter_settings(self):
        focusables = self._focusables()
        if not focusables:
            return False
        if self.focus not in focusables:
            self.focus = focusables[0]
        self.area = "settings"
        self._scroll_to()
        return True

    # -- keys --------------------------------------------------------------------------------
    def up(self):
        if self.area == "sections":
            if self.section > 0:
                self._switch(self.section - 1)
        elif self.area == "settings":
            focusables = self._focusables()
            if focusables:
                at = focusables.index(self.focus) if self.focus in focusables else 0
                self.focus = focusables[(at - 1) % len(focusables)]
                self._scroll_to()
        else:
            self.area = "sections"

    def down(self):
        if self.area == "sections":
            if self.section < len(self.definition.categories) - 1:
                self._switch(self.section + 1)
            else:
                self.area = "buttons"
        elif self.area == "settings":
            focusables = self._focusables()
            if focusables:
                at = focusables.index(self.focus) if self.focus in focusables else -1
                self.focus = focusables[(at + 1) % len(focusables)]
                self._scroll_to()
        else:
            self.area = "sections"

    def _switch(self, section):
        self.section = section
        self.focus = None
        self.offset = 0
        top = section * (SECTION_ROW + GAP)
        if top < self.sections_offset:
            self.sections_offset = top
        elif top + SECTION_ROW > self.sections_offset + SECTION_HEIGHT:
            self.sections_offset = top + SECTION_ROW - SECTION_HEIGHT

    def left(self):
        if self.area == "settings":
            if not self._step(-1):
                self.area = "sections"
        elif self.area == "buttons":
            self.button = max(0, self.button - 1)
        else:
            self.area = "buttons"                              # grouplist 9's onleft: 10

    def right(self):
        if self.area == "settings":
            self._step(1)
        elif self.area == "buttons":
            self.button = min(len(BUTTONS) - 1, self.button + 1)
        else:
            self._enter_settings()

    def _step(self, direction):
        """Left / Right on a spin or slider: its value. False if the focused control doesn't take them."""
        setting = self.settings[self.focus] if self.focus is not None else {}
        kind, key = setting.get("type"), setting.get("id")
        if kind in ("enum", "labelenum"):
            options = self.options(setting)
            if options:
                index = (self.spin_index(setting) + direction) % len(options)
                self.values[key] = options[index] if kind == "labelenum" else str(self.entries(setting)[index])
            return True
        if kind == "slider":
            low, step, high, option = self._slider(setting)
            value = min(high, max(low, _number(self.values.get(key), low) + direction * step))
            self.values[key] = "%d" % round(value) if option in ("int", "percent") else "%f" % value
            return True
        return False

    def choose(self):
        """Select. Returns what the app must do: None; ("ask", heading, value, hidden, key) for a typed value;
        ("action", action, closes); ("closed",) once OK / Cancel."""
        if self.area == "sections":
            self._enter_settings()
            return None
        if self.area == "buttons":
            number = BUTTONS[self.button][0]
            if number == 10:
                self.saved = dict(self.extra, **self.values)
                self.open = False
                return ("closed",)
            if number == 11:
                return self.cancel()
            self.values = self.definition.defaults()
            return None
        setting = self.settings[self.focus]
        kind, key = setting.get("type"), setting.get("id")
        if kind == "bool":
            self.values[key] = "false" if self.values.get(key) == "true" else "true"
        elif kind in ("enum", "labelenum"):
            self._step(1)
        elif kind == "action":
            action = setting.get("action", "")
            if action:
                closes = (setting.get("option") or "").lower() == "close"
                if closes:
                    self.saved = dict(self.extra, **self.values)
                    self.open = False
                return ("action", action, closes)
        elif kind in BUTTON_KINDS and key:
            label = self.definition.text(setting.get("label"), setting.get("subsetting") == "true")
            return ("ask", label, self.values.get(key, ""), setting.get("option") == "hidden", key)
        return None

    def answer(self, key, value):
        """A typed value (None: cancelled, left as it was)."""
        if value is not None and key in self.values:
            setting = next((s for _l, ss in self.definition.categories for s in ss if s.get("id") == key), {})
            if setting.get("type") == "time" and re.fullmatch(r"\d{1,2}:\d{2}", value.strip()):
                hours, minutes = value.strip().split(":")
                value = "%02d:%02d" % (int(hours) % 24, int(minutes) % 60)
            self.values[key] = value

    def cancel(self):
        self.open = False
        self.saved = None
        return ("closed",)

    # -- drawing ------------------------------------------------------------------------------
    def view(self):
        sections = [{"label": label, "current": i == self.section,
                     "focused": self.area == "sections" and i == self.section}
                    for i, (label, _settings) in enumerate(self.definition.categories)]
        rows = []
        placed = list(self.rows())
        total = placed[-1][1] + ROW if placed else 0
        # Only the rows in sight, and a list's height either side for the glide: Rerack Presets has 375, and
        # making them all on screen at each visit held the window up a second on the boxes (the owner, 2026-12-12).
        # Kodi's grouplist only draws what's in its box too.
        top, bottom = self.offset - LIST_HEIGHT, self.offset + 2 * LIST_HEIGHT     # (not low / high: a slider's)
        for index, y in placed:
            if y + ROW + 10 < top or y > bottom:
                continue
            setting = self.settings[index]
            kind = setting.get("type")
            row = {"y": y - self.offset, "kind": kind, "focused": self.area == "settings" and index == self.focus,
                   "enabled": self.enabled(index),
                   "label": kodi_markup(self.definition.text(setting.get("label"), setting.get("subsetting") == "true"))}
            if kind == "bool":
                row["on"] = self.values.get(setting["id"]) == "true"
            elif kind in ("enum", "labelenum"):
                options = self.options(setting)
                row["value"] = options[self.spin_index(setting)] if options else ""
            elif kind == "slider":
                low, _step, high, _option = self._slider(setting)
                value = _number(self.values.get(setting["id"]), low)
                row["value"] = self.slider_text(setting)
                row["fraction"] = (value - low) / (high - low) if high > low else 0.0
            elif kind in BUTTON_KINDS:
                row["value"] = self.shown(setting) if setting.get("id") else setting.get("default", "")
            rows.append(row)
        return {"open": self.open, "heading": self.heading, "sections": sections, "rows": rows,
                "sectionsOffset": self.sections_offset,
                "buttons": [{"label": label, "width": width, "focused": self.area == "buttons" and i == self.button}
                            for i, (_n, label, width) in enumerate(BUTTONS)],
                "scroll": {"offset": self.offset, "total": total, "height": LIST_HEIGHT}}
