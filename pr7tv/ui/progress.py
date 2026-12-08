"""Kodi's two progress dialogs, as a script (Paragon Home's control panel) drives them over the bridge (no Qt).

- Progress: xbmcgui.DialogProgress, Kodi's CGUIDialogProgress on skin.paragon's DialogConfirm.xml (Kodi 17 draws
  OK, yes / no and progress with it): the heading, the text, the busy ring with the percentage (System.Progressbar,
  shown above 0), and Cancel (button 10, "No", Kodi's string 222) alone and focused, Yes hidden. Cancel or Back
  cancels: the heading gets " : Cancelling..." (16024) and iscanceled() says so; the script closes it.
- Background: xbmcgui.DialogProgressBG, Kodi's CGUIDialogExtendedProgressBar on DialogExtendedProgressBar.xml:
  modeless, at the bottom right, the heading (30), the message (31) and the percentage; with several at once Kodi
  shows each in turn for 2 s (ITEM_SWITCH_TIME_MS).
"""

SWITCH_SECONDS = 2.0


class Progress:
    close_seconds = 0.3

    def __init__(self, heading="", text=""):
        self.heading = heading
        self.text = text
        self.percent = 0
        self.canceled = False
        self.open = True

    def update(self, percent=None, text=None, heading=None):
        if percent is not None:
            self.percent = max(0, min(100, int(percent)))
        if text is not None:
            self.text = text
        if heading is not None:
            self.heading = heading

    def cancel(self):
        self.canceled = True

    def view(self):
        heading = self.heading + (" : Cancelling..." if self.canceled else "")
        return {"open": self.open, "heading": heading, "text": self.text, "progress": True,
                "percent": self.percent, "yes_no": False, "on_no": True, "no_label": "Cancel"}


class Background:
    """The background bars, one per DialogProgressBG; the window shows while any is unfinished."""

    def __init__(self, clock):
        self.clock = clock
        self.items = {}               # id: {"heading", "text", "percent"}
        self.order = []
        self.current = 0
        self.switched_at = 0.0

    def create(self, key, heading="", text=""):
        if key not in self.items:
            self.order.append(key)
        self.items[key] = {"heading": heading, "text": text, "percent": 0}
        if len(self.order) == 1:
            self.switched_at = self.clock()

    def update(self, key, percent=None, text=None, heading=None):
        item = self.items.get(key)
        if item is None:
            return
        if percent is not None:
            item["percent"] = max(0, min(100, int(percent)))
        if text is not None:
            item["text"] = text
        if heading is not None:
            item["heading"] = heading

    def close(self, key):
        if key in self.items:
            del self.items[key]
            self.order.remove(key)

    def view(self):
        if not self.order:
            return {"open": False}
        now = self.clock()
        if now - self.switched_at >= SWITCH_SECONDS:
            self.switched_at = now
            self.current += 1
        self.current %= len(self.order)
        item = self.items[self.order[self.current]]
        return {"open": True, "heading": item["heading"], "text": item["text"], "percent": item["percent"]}
