"""Kodi's select dialog (xbmcgui.Dialog().select) as the Paragon skin draws it (no Qt).

skin.paragon 720p/DialogSelect.xml -> the DialogSelect include (IncludesDialogs.xml): SETTINGS BG.png over
the whole screen, the heading (label 1) and the plain list (3: rows 51 apart in a 553x185 box from (100, 270);
Kodi 17's CGUIDialogSelect shows list 3 unless details are asked for, and hides the extra button 5).
The list moves as CGUIListContainer does: three rows to a page (CGUIBaseContainer::CalculateLayout:
(185 - 51) / 51 + 1), the cursor moving within the page and the list scrolling past it; Up on the first
row and Down on the last wrap round (<onup> / <ondown> are the list itself). Select gives the row, Back -1.
Dialog().multiselect (multi=True): Select ticks or unticks a row, Left / Right from the list go to the OK
button (5, "OK"; in group 10000, at (870, 628)), whose own navigation points at the hidden list 6, so it stays
there; OK gives the ticked rows in order, Back None. The cursor starts on the first row ticked beforehand.
The skin draws ticked rows as the others (its list's <selectedcolor> is the text colour), as on the boxes.
The dialog fades in (0.4 s background, 0.3 s the rest, zooming from 98 %) and out in 0.2 s; Dialog().select
returns once it has faded out.
"""

ROW = 51
ITEMS_PER_PAGE = max(int((185 - ROW) / ROW) + 1, 1)   # KodiList.page(185, 51)
CLOSE_SECONDS = 0.2


class KodiList:
    """A vertical Kodi list (CGUIListContainer): the cursor moves within a page, the list scrolls past it,
    Up on the first row and Down on the last wrap round (when the list has no <onup> / <ondown> of its
    own, or they name the list). per_page: CGUIBaseContainer::CalculateLayout,
    (height - focused row) / row + 1."""

    def __init__(self, count, per_page):
        self.count = count
        self.per_page = per_page
        self.cursor = 0
        self.offset = 0

    @staticmethod
    def page(height, row):
        return max(int((height - row) / row) + 1, 1)

    @property
    def selected(self):
        return self.offset + self.cursor

    def up(self):
        """CGUIListContainer::MoveUp(wrapAround=True)."""
        if self.cursor > 0:
            self.cursor -= 1
        elif self.offset:
            self.offset -= 1
        elif self.count:
            self.offset = max(self.count - self.per_page, 0)
            self.cursor = self.count - self.offset - 1

    def select_item(self, item):
        """CGUIListContainer::SelectItem: on the page if it's there, else first (earlier) or last (later)."""
        if not 0 <= item < self.count:
            return
        if self.offset <= item < self.offset + self.per_page:
            self.cursor = item - self.offset
        elif item < self.offset:
            self.cursor, self.offset = 0, item
        else:
            self.cursor = self.per_page - 1
            self.offset = item - self.cursor

    def down(self):
        """CGUIListContainer::MoveDown(wrapAround=True)."""
        if self.selected + 1 < self.count:
            if self.cursor + 1 < self.per_page:
                self.cursor += 1
            else:
                self.offset += 1
        else:
            self.cursor = self.offset = 0


class Select(KodiList):
    close_seconds = CLOSE_SECONDS

    def __init__(self, heading, labels, multi=False, preselect=()):
        self.heading = heading
        self.labels = [str(label) for label in labels]
        self.open = True
        self.multi = multi
        self.ticked = set(i for i in preselect if 0 <= i < len(self.labels)) if multi else set()
        self.on_button = False
        super().__init__(len(self.labels), ITEMS_PER_PAGE)
        if self.ticked:
            self.select_item(min(self.ticked))
        elif not multi and preselect:
            self.select_item(preselect[0])          # a settings list: the current choice

    def up(self):
        if not self.on_button:
            super().up()

    def down(self):
        if not self.on_button:
            super().down()

    def left(self):
        if self.multi:
            self.on_button = True          # list 3's <onleft> / <onright>: the button group

    right = left

    def choose(self):
        """Select. Single: closes with the row. Multi: on a row ticks / unticks it (None: still open); on OK
        closes with the ticked rows."""
        if not self.multi:
            self.open = False
            return self.selected if self.labels else -1
        if self.on_button:
            self.open = False
            return sorted(self.ticked)
        if self.labels:
            self.ticked ^= {self.selected}
        return None

    def cancel(self):
        """Back: closes with -1 (multi: None)."""
        self.open = False
        return None if self.multi else -1

    def view(self):
        return {"open": self.open, "heading": self.heading, "labels": self.labels,
                "cursor": self.cursor, "offset": self.offset, "multi": self.multi,
                "on_button": self.on_button, "list_focused": not self.on_button}
