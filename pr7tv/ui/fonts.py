"""The screens' font, and the numbers Kodi places text by.

The boxes draw with the Paragon skin's Bebas Neue (skin.paragon fonts/BebasNeue.ttf, version 1.002 of
2010). Its licence doesn't allow passing it on, so it isn't in this repository: PR7-TV uses that file
when it's in the data folder (DATA/fonts/BebasNeue.ttf; tools/try_pr7tv.sh copies it from a box) and its
own Bebas Neue 2.000 (SIL OFL, ui/fonts) otherwise. The two differ a little in shapes and metrics.

Kodi 17 puts a line of text by its font's "cell" (GUIFontTTF.cpp): ascender = the larger of the outline
box's top and the font's ascender, descender = the lower of the box's bottom and its descender, both in
font units; at a size in pixels they're rounded outwards, and the baseline sits that ascender below the
line's top. `metrics()` reads those numbers from the file; KodiLabel.qml does the rest.
"""

import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
BUNDLED = os.path.join(HERE, "fonts", "BebasNeue-Regular.ttf")


def font_path(data_dir=None):
    """The box's Bebas Neue if the data folder has it, else the bundled one."""
    if data_dir:
        boxes = os.path.join(data_dir, "fonts", "BebasNeue.ttf")
        if os.path.isfile(boxes):
            return boxes
    return BUNDLED


def metrics(path):
    """{"upm", "ascender", "descender", "height"} in font units: Kodi's cell (bbox vs hhea) and line height."""
    with open(path, "rb") as handle:
        data = handle.read()
    count = struct.unpack(">H", data[4:6])[0]
    tables = {}
    for i in range(count):
        name, _, offset, _ = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
        tables[name] = offset
    head, hhea = tables[b"head"], tables[b"hhea"]
    upm = struct.unpack(">H", data[head + 18:head + 20])[0]
    y_min, y_max = struct.unpack(">h", data[head + 38:head + 40])[0], struct.unpack(">h", data[head + 42:head + 44])[0]
    ascender, descender, gap = struct.unpack(">hhh", data[hhea + 4:hhea + 10])
    # "height": FreeType's line height (face->height: ascender - descender + line gap), which Kodi steps
    # a text box's lines by (GetLineHeight = size->metrics.height, rounded to whole pixels).
    return {"upm": upm, "ascender": max(y_max, ascender), "descender": min(y_min, descender),
            "height": ascender - descender + gap}
