"""Kodi's file browser (xbmcgui.Dialog().browse, a file) as the Paragon skin draws it (no Qt): the sidebar's
On Demand ("Browse Videos", the video sources, files ending .avi / .flv / .mkv / .mp4 / .strm / .ts).

skin.paragon 720p/FileBrowser.xml (a 1280x720 window): PTVL BG.png, the playing show's genre picture
(flags/genre/television|movies/<VideoPlayer.Genre>.png, else "Paragon Landscape v4.png"), the list (450:
rows 51 apart, five to a page, (260 - 51) / 51 + 1), its scrollbar (60) and the buttons Save (413, "Save":
Kodi's string 190) and Cancel (414) in a grouplist at (168, 648). No heading or path label: the skin has none.

As CGUIDialogFileBrowser: the root lists the sources; inside a source a ".." leads back (to the root from
the source's own folder); folders first, then the files the mask lets through, each by name (case and
numbers as Kodi sorts labels); hidden files left out. Select on a folder opens it (coming back up selects
the folder you came from), on a file picks it. Save is disabled while a folder is focused. Backspace (Kodi's
Back) goes up a folder, or closes at the root; Escape closes. List navigation from the window: Up wraps (its
<onup> is itself), Down off the end, and Left, go to the buttons; Right to the scrollbar (only there with
more than a page), where Up / Down turn a page each (Kodi's scrollbar) and Left goes back to the list. The
buttons: Left / Right between them, off either end and Up back to the list.

Sources: PR7-TV has no sources.xml; each video share it mounts is a source, named by the share (the box's
TELEVISION source also took in BUMPERS). Files are returned by their Kodi address (nfs://...), as Kodi did.
"""

import os
import re

from .select import KodiList

MASK = (".avi", ".flv", ".mkv", ".mp4", ".strm", ".ts")
ROWS = KodiList.page(260, 51)
CLOSE_SECONDS = 0.3


def natural_key(text):
    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.split(r"(\d+)", text.lower()) if part]


class FileBrowser:
    close_seconds = CLOSE_SECONDS

    def __init__(self, sources, mask=MASK):
        """sources: [(name, local folder, Kodi address of that folder)]."""
        self.sources = sorted(sources, key=lambda s: natural_key(s[0]))
        self.mask = tuple(m.lower() for m in mask)
        self.open = True
        self.focus = "list"            # "list", "scroll", "save", "cancel"
        self.history = {}
        self.folder = None             # (source index, local folder) or None at the root
        self.items = []
        self.list = KodiList(0, ROWS)
        self._update(None)

    # -- the folders -------------------------------------------------------------------------

    def _update(self, folder, select=None):
        items = []
        if folder is None:
            items = [{"label": name, "folder": True, "to": (i, local)} for i, (name, local, _) in enumerate(self.sources)]
        else:
            index, local = folder
            root = self.sources[index][1]
            parent = None if os.path.normpath(local) == os.path.normpath(root) else (index, os.path.dirname(local))
            items.append({"label": "..", "folder": True, "to": parent, "up": True})
            # scandir: the folder's listing says which entries are folders, without a look at each over the share (a
            # look each made a 1,200-folder share take 1.6 s to open on the owner's master, 2026-12-10)
            try:
                with os.scandir(local) as listing:
                    entries = [entry for entry in listing if not entry.name.startswith(".")]
            except OSError:
                entries = []
            folders, files = [], []
            for entry in entries:
                name, path = entry.name, os.path.join(local, entry.name)
                try:
                    is_folder = entry.is_dir()
                except OSError:
                    is_folder = False
                if is_folder:
                    folders.append({"label": name, "folder": True, "to": (index, path)})
                elif name.lower().endswith(self.mask):
                    files.append({"label": name, "folder": False, "file": self._address(index, path)})
            items += sorted(folders, key=lambda i: natural_key(i["label"]))
            items += sorted(files, key=lambda i: natural_key(i["label"]))
        self.folder = folder
        self.items = items
        self.list = KodiList(len(items), ROWS)
        wanted = select if select is not None else self.history.get(folder)
        for i, item in enumerate(items):
            if wanted is not None and item.get("to") == wanted and not item.get("up"):
                self.list.select_item(i)
                break

    def _address(self, index, path):
        _, local, recorded = self.sources[index]
        relative = os.path.relpath(path, local).replace(os.sep, "/")
        return recorded.rstrip("/") + "/" + relative

    def _focused(self):
        return self.items[self.list.selected] if self.items else None

    def save_enabled(self):
        item = self._focused()
        return bool(item) and not item["folder"]

    def scrollable(self):
        return len(self.items) > ROWS

    # -- keys (each returns the chosen file when the browser closes with one, else None) ----------

    def up(self):
        if self.focus == "list":
            self.list.up()
        elif self.focus == "scroll":
            self._scroll(-1)
        else:
            self.focus = "list"

    def down(self):
        if self.focus == "list":
            if self.list.selected + 1 < len(self.items):
                self.list.down()
            else:
                self._to_buttons()
        elif self.focus == "scroll":
            self._scroll(1)

    def _scroll(self, step):
        """GUIScrollBarControl::Move: a page a press (the list's cursor stays on its row, so the selection moves
        a page with it); nothing at either end (the scrollbar has no <onup> / <ondown>)."""
        top = max(len(self.items) - ROWS, 0)
        self.list.offset = min(max(self.list.offset + step * ROWS, 0), top)

    def _to_buttons(self):
        self.focus = "save" if self.save_enabled() else "cancel"

    def left(self):
        if self.focus == "list":
            self._to_buttons()
        elif self.focus == "scroll":
            self.focus = "list"
        elif self.focus == "cancel" and self.save_enabled():
            self.focus = "save"
        else:
            self.focus = "list"

    def right(self):
        if self.focus == "list":
            if self.scrollable():
                self.focus = "scroll"
        elif self.focus == "scroll":
            self._to_buttons()
        elif self.focus == "save":
            self.focus = "cancel"
        else:
            self.focus = "list"

    def choose(self):
        if self.focus == "cancel":
            self.open = False
            return None
        if self.focus == "save":
            item = self._focused()
            self.open = False
            return item["file"] if item and not item["folder"] else None
        if self.focus != "list":
            return None
        item = self._focused()
        if item is None:
            return None
        if item["folder"]:
            self.history[self.folder] = item.get("to") if not item.get("up") else None
            came_from = self.folder
            self._update(item["to"], select=came_from if item.get("up") else None)
            return None
        self.open = False
        return item["file"]

    def back(self):
        """Kodi's Back (Backspace): up a folder; at the root, closes."""
        if self.folder is None:
            self.open = False
            return
        self.history[self.folder] = self._focused().get("to") if self._focused() else None
        came_from = self.folder
        parent = self.items[0]["to"] if self.items and self.items[0].get("up") else None
        self._update(parent, select=came_from)

    def cancel(self):
        """Escape (Kodi's Previous Menu): closes."""
        self.open = False

    def view(self):
        return {"open": self.open, "labels": [item["label"] for item in self.items],
                "cursor": self.list.cursor, "offset": self.list.offset, "focus": self.focus,
                "save_enabled": self.save_enabled(), "scrollable": self.scrollable()}
