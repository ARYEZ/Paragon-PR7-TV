"""Kodi's select dialog (xbmcgui.Dialog().select) as the Paragon skin draws it (no Qt).

skin.paragon 720p/DialogSelect.xml -> the DialogSelect include (IncludesDialogs.xml): SETTINGS BG.png over
the whole screen, the heading (label 1) and the plain list (3: rows 51 apart in a 553x185 box from (100, 270);
Kodi 17's CGUIDialogSelect shows list 3 unless details are asked for, and hides the extra button 5).
The list moves as CGUIListContainer does: three rows to a page (CGUIBaseContainer::CalculateLayout:
(185 - 51) / 51 + 1), the cursor moving within the page and the list scrolling past it; Up on the first
row and Down on the last wrap round (<onup> / <ondown> are the list itself). Select gives the row, Back -1.
The dialog fades in (0.4 s background, 0.3 s the rest, zooming from 98 %) and out in 0.2 s; Dialog().select
returns once it has faded out.
"""

ROW = 51
ITEMS_PER_PAGE = max(int((185 - ROW) / ROW) + 1, 1)
CLOSE_SECONDS = 0.2


class Select:
    def __init__(self, heading, labels):
        self.heading = heading
        self.labels = [str(label) for label in labels]
        self.open = True
        self.cursor = 0
        self.offset = 0

    @property
    def selected(self):
        return self.offset + self.cursor

    def up(self):
        """CGUIListContainer::MoveUp(wrapAround=True)."""
        if self.cursor > 0:
            self.cursor -= 1
        elif self.offset:
            self.offset -= 1
        elif self.labels:
            self.offset = max(len(self.labels) - ITEMS_PER_PAGE, 0)
            self.cursor = len(self.labels) - self.offset - 1

    def down(self):
        """CGUIListContainer::MoveDown(wrapAround=True)."""
        if self.selected + 1 < len(self.labels):
            if self.cursor + 1 < ITEMS_PER_PAGE:
                self.cursor += 1
            else:
                self.offset += 1
        else:
            self.cursor = self.offset = 0

    def choose(self):
        """Select: closes with the row."""
        self.open = False
        return self.selected if self.labels else -1

    def cancel(self):
        """Back: closes with -1."""
        self.open = False
        return -1

    def view(self):
        return {"open": self.open, "heading": self.heading, "labels": self.labels,
                "cursor": self.cursor, "offset": self.offset}
