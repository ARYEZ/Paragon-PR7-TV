"""Kodi's yes/no and OK dialogs (xbmcgui.Dialog().yesno / .ok) as the Paragon skin draws them (no Qt).

skin.paragon 720p/DialogConfirm.xml: CONFIRM BG.png, the heading (label 1 at (20, 205): the window has three
label 1s, but Kodi's SendControlMessage gives the text to the first visible one that takes it; the others
keep "-", which Kodi shows as nothing), the text (textbox 9)
and, in a centred horizontal grouplist, Yes (11) and No (10). Kodi's grouplist places its controls itself
(their <posx> / <posy> count for nothing without <usecontrolcoords>): Yes at 135, No at 315, both at 628.
The OK dialog hides No and calls Yes "OK" (CGUIDialogOK), which then sits alone in the middle (225).
Yes has the focus when it opens (defaultcontrol 11, always); Left / Right move between the two.
Select gives the focused button; Back is No (OK: just closes). The content slides down 35 px and fades
in (0.3 s / 0.2 s) and goes the same way out; Kodi's dialog returns once it's gone (0.3 s).
"""

CLOSE_SECONDS = 0.3


class Confirm:
    close_seconds = CLOSE_SECONDS

    def __init__(self, heading, text, yes_no=True, yes_label="", no_label=""):
        self.heading = heading
        self.text = text
        self.yes_no = yes_no
        self.yes_label, self.no_label = yes_label, no_label      # Dialog().yesno's yeslabel / nolabel
        self.open = True
        self.on_no = False

    def up(self):
        pass

    down = up

    def left(self):
        if self.yes_no:
            self.on_no = not self.on_no

    right = left

    def choose(self):
        self.open = False
        return not self.on_no if self.yes_no else True

    def cancel(self):
        self.open = False
        return False if self.yes_no else True

    def view(self):
        return {"open": self.open, "heading": self.heading, "text": self.text,
                "yes_no": self.yes_no, "on_no": self.on_no, "yes_label": self.yes_label, "no_label": self.no_label}
