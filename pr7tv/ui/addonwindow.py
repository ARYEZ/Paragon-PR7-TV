"""A Kodi add-on's own window (xbmcgui.WindowXMLDialog over the add-on's XML) on PR7-TV, no Qt: Paragon Transit's
speed dial (script.paragon.transit.SpeedDial.xml, 1080i). The add-on runs in its own process (pr7tv/transit) and
keeps what Kodi keeps for a script (its window properties, its focus when it sets one); this is the window: the
XML's controls placed by Kodi's rules, drawn with the script's properties by qml/AddonWindow.qml, and the remote's
keys turned into what Kodi tells the script.

Placed as Kodi 17's CGUIControlFactory places them (GetDimensions: left / right / centerleft / width, or the older
posx / posy; a group's controls inside the group; "r" from the far edge, "%" of the parent), after the skin's
defaults for the control's type (skin.paragon 720p/defaults.xml, appended to each control as CGUIIncludes does, the
first tag of a name winning: a button with no <textoffsetx> gets 40). Colours by skin.paragon's names
(colors/defaults.xml: "white" is FFF1F1F1). Labels: $INFO[Window.Property(name)] is the script's property (names
compared without case, as Kodi keeps them); a label of nothing but digits would be one of Kodi's strings, and no
label here is one. Textures: from the folders given, in order (Kodi's texture manager looks in the skin, then the
add-on's media: the caller says which of PR7-TV's folders stands for which); "-" or none draws nothing.

Keys, as Kodi's keymap and window do them: arrows move the focus by the focused control's <onup> / <ondown> /
<onleft> / <onright> (none: it stays; one pointing at itself: it stays), then the script hears the action (Kodi 17
WindowXML::OnAction: the window's own handling first, then the Python callback, so the script's getFocusId is
already the new control); Select is a click on the focused button (onClick, then onAction 7); Backspace is Back
(92), Escape Previous menu (10), C / Menu the context menu (117: a long press on the remote).
"""

import os
import re
import xml.etree.ElementTree as ET

ACTION_MOVE_LEFT, ACTION_MOVE_RIGHT, ACTION_MOVE_UP, ACTION_MOVE_DOWN = 1, 2, 3, 4
ACTION_PREVIOUS_MENU, ACTION_NAV_BACK, ACTION_CONTEXT_MENU = 10, 92, 117
MOVES = {ACTION_MOVE_LEFT: "onleft", ACTION_MOVE_RIGHT: "onright", ACTION_MOVE_UP: "onup", ACTION_MOVE_DOWN: "ondown"}

SKIN_DEFAULTS = {   # skin.paragon 720p/defaults.xml, the types an add-on window here uses
    "image": [("left", "0"), ("top", "0"), ("texture", "-")],
    "label": [("height", "30"), ("label", "-"), ("font", "FontSize_30"), ("align", "left"), ("aligny", "center"),
              ("textcolor", "77white"), ("focusedcolor", "white")],
    "button": [("left", "0"), ("top", "0"), ("width", "295"), ("height", "50"), ("font", "FontSize_26"),
               ("textcolor", "77white"), ("focusedcolor", "black"), ("align", "left"), ("aligny", "center"),
               ("textwidth", "630"), ("textoffsetx", "40"), ("textoffsety", "7"), ("texturefocus", "buttons/focus.png"),
               ("texturenofocus", "")],
}
COLOURS = {"white": "FFF1F1F1", "grey": "FFB4B4B4", "black": "FF000000", "red": "FFCE2221", "blue": "FF04AEDA",
           "33white": "33FFFFFF", "44white": "44FFFFFF", "55white": "55FFFFFF", "66white": "66FFFFFF",
           "77white": "77FFFFFF", "88white": "88FFFFFF", "99white": "99FFFFFF", "aawhite": "AAFFFFFF",
           "bbwhite": "BBFFFFFF", "eewhite": "EEFFFFFF"}      # skin.paragon colors/defaults.xml
INFO = re.compile(r"\$INFO\[Window\.Property\(([^)]*)\)\]", re.IGNORECASE)


def colour(value, default="FFFFFFFF"):
    """A Kodi colour (a skin name or AARRGGBB) as "#AARRGGBB" for QML."""
    value = (value or "").strip()
    found = COLOURS.get(value.lower(), value) if value else default
    return "#" + found.lower() if re.fullmatch(r"[0-9a-fA-F]{8}", found) else "#" + default.lower()


def _tag(node, name):
    element = node.find(name)
    return element.text.strip() if element is not None and element.text and element.text.strip() else None


def _string(node, name):
    element = node.find(name)
    return None if element is None else (element.text or "").strip()


def parse_position(text, parent):
    """CGUIControlFactory::ParsePosition: a number, then "r" (from the far edge) or "%"."""
    match = re.match(r"\s*([-+]?(\d+(\.\d*)?|\.\d+)([eE][-+]?\d+)?)", text or "")
    value = float(match.group(1)) if match else 0.0
    rest = (text or "")[match.end():] if match else (text or "")
    if rest.startswith("r"):
        value = parent - value
    elif rest.startswith("%"):
        value = value * parent / 100.0
    return value


def _position(node, name, parent):
    text = _tag(node, name)
    return (True, parse_position(text, parent)) if text is not None else (False, None)


def get_dimensions(node, left_tag, right_tag, center_left_tag, center_right_tag, width_tag, parent, left, width):
    """CGUIControlFactory::GetDimensions: (both found, left, width)."""
    center = right = 0.0
    has_left, value = _position(node, left_tag, parent)
    if has_left:
        left = value
    has_center, value = _position(node, center_left_tag, parent)
    if has_center:
        center = value
    else:
        found, value = _position(node, center_right_tag, parent)
        if found:
            center, has_center = parent - value, True
    has_right = False
    found, value = _position(node, right_tag, parent)
    if found:
        right, has_right = parent - value, True
    has_width, value = _position(node, width_tag, parent)
    if has_width:
        width = value
    if not has_left:
        if has_center:
            if has_width:
                left, has_left = center - width / 2, True
            elif has_right:
                width = (right - center) * 2
                left, has_left = right - width, True
        elif has_right and has_width:
            left, has_left = right - width, True
    if not has_width:
        if has_right:
            width, has_left = max(0.0, right - left), True
        elif has_center:
            if has_left:
                width, has_width = max(0.0, (center - left) * 2), True
            elif 0 < center < parent:
                width = max(0.0, min(parent - center, center) * 2)
                left, has_left, has_width = center - width / 2, True, True
        elif has_left:
            width = max(0.0, parent - left)
    return has_left and has_width, left, width


def rectangle(node, parent_width, parent_height, is_label):
    align = _tag(node, "align") or "left"
    x = y = width = height = 0.0
    found, x, width = get_dimensions(node, "left", "right", "centerleft", "centerright", "width", parent_width, x, width)
    if not found:
        has, value = _position(node, "posx", parent_width)
        if has:
            x = value
            if is_label and align == "right":
                x -= width
        if not width:
            width = max(parent_width - x, 0.0)
    found, y, height = get_dimensions(node, "top", "bottom", "centertop", "centerbottom", "height",
                                      parent_height, y, height)
    if not found:
        has, value = _position(node, "posy", parent_height)
        if has:
            y = value
        if not height:
            height = max(parent_height - y, 0.0)
    return x, y, width, height


def apply_defaults(control):
    has_posx, has_posy = control.find("posx") is not None, control.find("posy") is not None
    for name, value in SKIN_DEFAULTS.get(control.get("type"), ()):
        if has_posx and name in ("left", "right", "centerleft", "centerright"):
            continue
        if has_posy and name in ("top", "bottom", "centertop", "centerbottom"):
            continue
        ET.SubElement(control, name).text = value


def _font(node):
    """FontSize_N -> N (sized for the 720p skin, as KodiLabel takes it); 0 for none (Kodi draws nothing)."""
    match = re.fullmatch(r"(?i)fontsize_(\d+)", _string(node, "font") or "")
    return int(match.group(1)) if match else 0


def _number(node, name, default=0.0):
    text = _tag(node, name)
    try:
        return float(text) if text is not None else default
    except ValueError:
        return default


class AddonWindow:
    close_seconds = 0.0             # the XML has no animations: it goes at once

    def __init__(self, xml, media_folders=(), window_id=0):
        self.xml = xml
        self.window_id = window_id
        self.media_folders = [folder for folder in media_folders if folder]
        root = ET.parse(xml).getroot()
        found = root.findtext("defaultcontrol")
        self.controls = []          # drawn, in order (later over earlier)
        self.navigation = {}        # button id -> {"onup": id, ...}
        self._walk(root.find("controls"), 0.0, 0.0, 1920.0, 1080.0)
        focusable = [c["id"] for c in self.controls if c["type"] == "button"]
        self.focus = int(found) if found and found.strip().isdigit() and int(found) in focusable else \
            (focusable[0] if focusable else None)
        self.properties = {}
        self.open = True

    def _walk(self, node, px, py, pw, ph):
        if node is None:
            return
        for control in node.findall("control"):
            apply_defaults(control)
            kind = control.get("type")
            x, y, w, h = rectangle(control, pw, ph, kind == "label")
            if kind == "group":
                self._walk(control, px + x, py + y, w, h)
                continue
            item = {"type": kind, "x": px + x, "y": py + y, "width": w, "height": h}
            if kind == "image":
                item["texture"] = self.texture(_string(control, "texture"))
            elif kind in ("label", "button"):
                item.update(label=_string(control, "label") or "", font=_font(control),
                            align=_string(control, "align") or "left", aligny=_string(control, "aligny") or "top",
                            color=colour(_string(control, "textcolor")))
            if kind == "button":
                control_id = int(control.get("id") or 0)
                item.update(id=control_id, focused_color=colour(_string(control, "focusedcolor")),
                            focus_texture=self.texture(_string(control, "texturefocus")),
                            nofocus_texture=self.texture(_string(control, "texturenofocus")),
                            offset_x=_number(control, "textoffsetx"))
                self.navigation[control_id] = {
                    move: int(_tag(control, move)) for move in MOVES.values()
                    if (_tag(control, move) or "").isdigit()}
            elif kind not in ("image", "label"):
                continue                    # nothing else is in the windows this draws
            self.controls.append(item)

    def texture(self, name):
        """The file a texture name is, from the first of the media folders that has it; "" for none."""
        if not name or name == "-":
            return ""
        for folder in self.media_folders:
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                return path
        return ""

    # -- the remote ----------------------------------------------------------------------------------------------
    def move(self, action):
        """An arrow (Kodi's action id): the focus moves by the focused button's navigation. The focus after it."""
        target = self.navigation.get(self.focus, {}).get(MOVES[action])
        if target is not None and target in self.navigation:
            self.focus = target
        return self.focus

    def set_focus(self, control_id):
        if control_id in self.navigation:
            self.focus = control_id

    def label(self, text):
        return INFO.sub(lambda match: self.properties.get(match.group(1).strip().lower(), ""), text or "")

    def view(self):
        drawn = []
        for item in self.controls:
            item = dict(item)
            if "label" in item:
                item["text"] = self.label(item.pop("label"))
            if item["type"] == "button":
                item["focused"] = item["id"] == self.focus
            drawn.append(item)
        return {"open": self.open, "controls": drawn}
