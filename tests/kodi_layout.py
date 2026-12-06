"""Where Kodi 17 puts a window's controls: CGUIControlFactory's rules (Krypton), for the tests.

Each control's rectangle is worked out as Kodi does it, from <left> / <right> / <centerleft> / <width>
(GetDimensions) or else the older <posx> (a right-aligned label's <posx> is its right edge), the same
for top / height, with positions ending in "r" counted from the parent's far edge and "%" of its size,
a missing width or height reaching the end of the parent, and a group's controls placed in the group.

The skin's defaults come first (CGUIIncludes::ResolveIncludesForNode): Kodi adds each tag of the skin's
<default type="..."> to the end of every control of that type (not <left> / <top> and the like when the
control has <posx> / <posy>), and reads the first tag of a name, so a default only counts where the
window leaves the tag out. A tag that's there but empty (<font/>) still wins: a label with <font/> has no
font, and Kodi draws nothing. SKIN_DEFAULTS are the values of the Paragon skin's 720p/defaults.xml that
matter here (as applied on the boxes; values only, not the skin's file).
"""

import re
import xml.etree.ElementTree as ET


SKIN_DEFAULTS = {
    "label": [("height", "30"), ("label", "-"), ("font", "FontSize_30"), ("align", "left"),
              ("aligny", "center"), ("textcolor", "77white")],
    "fadelabel": [("left", "80"), ("top", "60"), ("font", "FontSize_18"), ("align", "left"),
                  ("aligny", "center"), ("textcolor", "77white")],
    "textbox": [("width", "410"), ("height", "215"), ("font", "FontSize_18"), ("textcolor", "white"),
                ("align", "left")],
    "image": [("left", "0"), ("top", "0"), ("texture", "-")],
}


def apply_defaults(control, defaults=SKIN_DEFAULTS):
    """Append the skin's defaults for this control's type, as Kodi does before reading it."""
    has_posx, has_posy = control.find("posx") is not None, control.find("posy") is not None
    for name, value in defaults.get(control.get("type"), ()):
        if has_posx and name in ("left", "right", "centerleft", "centerright"):
            continue
        if has_posy and name in ("top", "bottom", "centertop", "centerbottom"):
            continue
        element = ET.SubElement(control, name)
        element.text = value


def _tag(node, name):
    """The text of the first tag of that name (GetPosition reads the first), or None if missing or empty."""
    element = node.find(name)
    return element.text if element is not None and element.text and element.text.strip() else None


def _string(node, name):
    """XMLUtils::GetString: the first tag's text, "" if it's empty, None if there's no tag."""
    element = node.find(name)
    if element is None:
        return None
    return (element.text or "").strip()


def parse_position(text, parent):
    """CGUIControlFactory::ParsePosition: strtod, then an "r" or "%" suffix."""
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
    """CGUIControlFactory::GetDimensions, line for line: (both found, left, width)."""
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
    has_width, value = _position(node, width_tag, parent)     # ("auto" isn't used in these windows)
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
    """CGUIControlFactory::Create's position and size, relative to the parent (no containers here)."""
    align = _tag(node, "align") or "left"
    x = y = width = height = 0.0
    found, x, width = get_dimensions(node, "left", "right", "centerleft", "centerright", "width",
                                     parent_width, x, width)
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


def controls(path, width=1920.0, height=1080.0, defaults=SKIN_DEFAULTS):
    """Every control that isn't a group, the skin's defaults applied: dicts of type, id, description, x, y,
    width, height, align, aligny, font ("" = none: not drawn), textcolor, shadowcolor (None when not given)."""
    out = []

    def walk(node, px, py, pw, ph):
        for control in node.findall("control"):
            apply_defaults(control, defaults)
            kind = control.get("type")
            x, y, w, h = rectangle(control, pw, ph, kind == "label")
            if kind == "group":
                walk(control, px + x, py + y, w, h)
                continue
            out.append({"type": kind, "id": control.get("id"), "description": _tag(control, "description"),
                        "x": px + x, "y": py + y, "width": w, "height": h,
                        "align": _string(control, "align") or "left", "aligny": _string(control, "aligny") or "top",
                        "font": _string(control, "font"), "textcolor": _string(control, "textcolor"),
                        "shadowcolor": _string(control, "shadowcolor")})

    walk(ET.parse(path).getroot().find("controls"), 0.0, 0.0, width, height)
    return out
