# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

The speed dial window: two columns of numbered slots.

Built to match Paragon TV's SpeedDialWindow, because that is the window this
ecosystem's muscle memory belongs to. The shape is taken from it deliberately:

  * a WindowXMLDialog over a skin file of our own, not a stock dialog
  * control ids encoding the card, 92xx down the left column and 93xx down
    the right, so a card's place in its column is `id - 9200` or `id - 9300`
    -- and with five slots on four cards, which slot that card shows depends
    on how far the view has scrolled
  * everything drawn from window properties the Python side sets
  * clicking a slot that is set acts on it; clicking an empty one offers to
    set it; holding opens the fuller menu -- except the log slot, which picks
    one file out of the box's temp rather than copying the whole of it
  * and the rule that matters most -- **the window never acts**. It records
    what was chosen and closes, and the caller carries it out.

That last one is what keeps this file small. Every action the board can
produce already exists on ControlPanel and is already tested; the window
chooses, and gui.py does.

What can and cannot be checked off the device
---------------------------------------------
Board, slot_for, properties and perform are ordinary objects and functions
with no Kodi in them, and the tests drive those directly. The window class
itself cannot be: doModal needs a running Kodi and the XML only renders
inside one. So the split here is not tidiness, it is the line between what a
test can reach and what only the television can show.
"""

import xbmcgui

import addon_utils as utils
import places as places_lib

# Paragon TV's numbering, kept so the two windows read the same way.
LEFT_BASE = 9200
RIGHT_BASE = 9300
BOX_BUTTON = 9400

LEFT = 'Left'
RIGHT = 'Right'

# Four cards down each column, and five slots. So a card is a window onto the
# list rather than a slot itself, and which slot it shows depends on how far
# the board has been scrolled.
CARD_COUNT = 4

# Kodi's own move actions. Handled here because the fifth slot has to be
# reachable with the same four buttons.
ACTION_MOVE_UP = 3
ACTION_MOVE_DOWN = 4

# Where a press scrolls instead of moving, and which way. These three cards
# have their navigation pointed at themselves in the XML, so Kodi moves no
# focus and the press is free to mean something else.
#
# The right column's top card is not among them: its up goes to the box name,
# which is how that button is reached at all. Scrolling back up is the left
# column's job. The view stops at its ends rather than wrapping, and down on
# the last card with nothing below goes to the box name instead.
SCROLL_AT = {
    LEFT_BASE + 1: -1,
    LEFT_BASE + CARD_COUNT: 1,
    RIGHT_BASE + CARD_COUNT: 1,
}

# Kodi's long-press / context-menu action, which Paragon TV uses for the same
# purpose: the fuller menu without leaving the direct-select behaviour behind.
ACTION_CONTEXT_MENU = 117
ACTION_PREVIOUS_MENU = (9, 10, 92, 216, 247, 257, 275, 61467, 61448)

WINDOW_XML = 'script.paragon.transit.SpeedDial.xml'


def card_for(control_id):
    """(side, card) for a card button, or None if it is not one.

    Card is 0-based down the column. It is not the slot: with five slots and
    four cards, which slot a card shows is the board's business.
    """
    for base, side in ((LEFT_BASE, LEFT), (RIGHT_BASE, RIGHT)):
        number = control_id - base
        if 1 <= number <= CARD_COUNT:
            return side, number - 1
    return None


class Board(object):
    """What the window is showing, and what a press on it means.

    Holds the one piece of state the window has of its own: which box the
    right column is currently pointed at.
    """

    def __init__(self, app):
        self.app = app
        self.box_index = 0
        self.offset = 0

    # -- what is on screen -------------------------------------------------

    def boxes(self):
        """Every box except this one, in the order they were added."""
        return [host for host in self.app.places
                if host.get('id') != places_lib.LOCAL_ID]

    def box(self):
        """The box the right column is showing, or None if there are none."""
        found = self.boxes()
        if not found:
            return None
        return found[self.box_index % len(found)]

    def cycle(self, step=1):
        """Move the right column to the next box."""
        found = self.boxes()
        if found:
            self.box_index = (self.box_index + step) % len(found)

    # -- which slots are on the cards --------------------------------------

    def slot_at(self, card):
        """The slot the card at `card` is showing."""
        return card + self.offset

    def scroll(self, step=1):
        """Move the view by `step` cards. True if it moved.

        Stops at the ends rather than wrapping. Up at the top of the left
        column already comes back, so a wrap at the bottom would be a second
        way to do the same thing -- and it would leave a press at the bottom
        of the list meaning "go back to the top", which is not what pressing
        down anywhere else does.
        """
        span = places_lib.SLOT_COUNT - CARD_COUNT
        moved = min(max(self.offset + step, 0), max(span, 0))
        if moved == self.offset:
            return False
        self.offset = moved
        return True

    def _slot_text(self, host, index):
        """(name, detail) for one slot, as the two lines the window draws."""
        if host is None:
            return '(no other box)', 'Hold the box name to add one'
        entry = places_lib.slot(host, index)
        if entry is None:
            return '(not set)', 'Select to set it'
        if entry['rel']:
            return entry['name'], entry['rel']
        own = entry.get('base')
        if own:
            # A slot pointed somewhere of its own has no rel to show, so the
            # small line is the folder's own name, which is what it is for.
            return entry['name'], places_lib.tail(own) or own
        return entry['name'], 'the top of the folder'

    def properties(self):
        """Everything the window draws, as {property name: value}.

        Returned as a dict rather than set here so a test can read what would
        be shown without a window to show it in.
        """
        local = self.app.local_host()
        box = self.box()
        found = self.boxes()

        # Nothing for the left column: it is always this box, and the
        # background is branded, so a heading and a title were both repeating
        # what the window already showed. Nor a hint along the bottom, which
        # said what four buttons and a back press teach on the second use.
        values = {}
        if box is None:
            values['Transit.Box.Name'] = 'No other box'
        elif len(found) == 1:
            values['Transit.Box.Name'] = box['name']
        else:
            # The arrows say the name is a button. With one box there is
            # nothing to move to, so they would be a lie.
            values['Transit.Box.Name'] = '<  %s  >' % box['name']

        for card in range(CARD_COUNT):
            position = card + 1
            index = self.slot_at(card)
            # The number is the slot's, not the card's, so it changes when the
            # view scrolls -- which is the whole reason it is drawn again
            # rather than painted onto the artwork. It comes from here because
            # Kodi reads a label that is nothing but digits as a localised
            # string id, and <label>1</label> draws "Pictures".
            values['Transit.Number%d' % position] = str(index + 1)
            name, detail = self._slot_text(local, index)
            values['Transit.Left%d.Name' % position] = name
            values['Transit.Left%d.Detail' % position] = detail
            name, detail = self._slot_text(box, index)
            values['Transit.Right%d.Name' % position] = name
            values['Transit.Right%d.Detail' % position] = detail
        return values

    # -- what a press means ------------------------------------------------

    def choose(self, control_id, held=False):
        """What pressing `control_id` asks for, or None if it asks nothing.

        The same rules Paragon TV's speed dial uses: a slot that is set acts,
        an empty one offers to be set, and holding opens the fuller menu.
        """
        if control_id == BOX_BUTTON:
            return ('places',) if held else ('box', 1)

        found = card_for(control_id)
        if found is None:
            return None
        side, card = found
        index = self.slot_at(card)

        if side == LEFT:
            if held:
                return ('menu', index, places_lib.LOCAL_ID)
            if places_lib.slot(self.app.local_host(), index) is None:
                return ('edit', places_lib.LOCAL_ID, index)
            # The log slot fetches from either column. Left is send everywhere
            # else, but a button that refuses is worse than a button that does
            # the only thing that slot does.
            if places_lib.fetch_only(index):
                return ('one', index)
            return ('send', index)

        box = self.box()
        if box is None:
            return ('places',)
        if held:
            # The box this column is showing, not this one. Holding here and
            # being given this box's folders to choose from is the same
            # mistake as a right-aligned label drawing off its button: the
            # window knows which side was pressed and nothing was told.
            return ('menu', index, box['id'])
        if places_lib.slot(box, index) is None:
            return ('edit', box['id'], index)
        if places_lib.fetch_only(index):
            return ('one', index)
        return ('get', index)


def after_a_down_press(board):
    """Where a down press at the bottom of a column leaves things.

    None when the view scrolled, there being nothing else to do. The box
    button's id when there was nothing below to scroll to: that button is the
    next thing below a column, and going there beats wrapping, which would
    make down at the bottom mean the same as up at the top.
    """
    if board.scroll(1):
        return None
    return BOX_BUTTON


def perform(board, panel, action):
    """Carry out what the board chose. True to reopen the window.

    Everything here is a call into ControlPanel, which is the point: the
    window adds a way to ask for things that already work, rather than a
    second implementation of them.
    """
    if not action:
        return False

    kind = action[0]
    if kind == 'box':
        board.cycle(action[1])
    elif kind == 'places':
        panel.places_menu()
    elif kind == 'menu':
        panel.slot_menu(action[1], action[2])
    elif kind == 'edit':
        panel.edit_slot(action[1], action[2])
    elif kind in ('send', 'get', 'one'):
        box = board.box()
        local = board.app.local_host()
        if box is None or local is None:
            utils.force_notify('There is no other box set up yet')
        elif kind == 'send':
            panel.sync_slot(action[1], local, box)
        elif kind == 'one':
            # The log slot's folder is a box's whole temp: caches, fonts,
            # scrapers and a database beside the two logs. Copying all of it
            # to read one file is not what the button is for.
            panel.copy_one_file(action[1], box, local)
        else:
            panel.sync_slot(action[1], box, local)
    return True


class SpeedDialWindow(xbmcgui.WindowXMLDialog):
    """The window itself. Chooses; never acts."""

    def __init__(self, *args, **kwargs):
        xbmcgui.WindowXMLDialog.__init__(self, *args, **kwargs)
        self.board = None
        self.action = None

    def onInit(self):
        self._draw()

    def _draw(self):
        """Put everything the board is showing onto the window."""
        if self.board is None:
            return
        for name, value in self.board.properties().items():
            self.setProperty(name, value)

    def onClick(self, control_id):
        self._record(control_id, held=False)

    def onAction(self, action):
        action_id = action.getId()
        if action_id in ACTION_PREVIOUS_MENU:
            self.action = None
            self.close()
        elif action_id == ACTION_CONTEXT_MENU:
            self._record(self.getFocusId(), held=True)
        elif action_id in (ACTION_MOVE_UP, ACTION_MOVE_DOWN):
            self._scroll(action_id)

    def _scroll(self, action_id):
        """Move the view when the press was at an end of a column.

        The one thing this window does rather than records. Scrolling is not
        something the caller could carry out on its behalf, and closing the
        window to move the view by one card would be absurd.
        """
        if self.board is None:
            return
        step = SCROLL_AT.get(self.getFocusId())
        if step is None:
            return
        if step < 0 and action_id != ACTION_MOVE_UP:
            return
        if step > 0 and action_id != ACTION_MOVE_DOWN:
            return

        if step < 0:
            if self.board.scroll(step):
                self._draw()
            return

        landed = after_a_down_press(self.board)
        if landed is None:
            self._draw()
        else:
            self.setFocusId(landed)

    def _record(self, control_id, held):
        """Take the decision and close, for the caller to carry out."""
        if self.board is None:
            return
        chosen = self.board.choose(control_id, held=held)
        if chosen is None:
            return
        self.action = chosen
        self.close()


def run(app, panel):
    """Open the speed dial, and keep reopening it until the user backs out.

    Reopened rather than kept alive because every action closes it -- which
    is Paragon TV's shape, and it means a copy's own progress dialog and
    confirmations are never fighting a modal window for the screen.
    """
    board = Board(app)
    while True:
        window = SpeedDialWindow(WINDOW_XML, utils.ADDON_PATH, 'default')
        window.board = board
        try:
            window.doModal()
            chosen = window.action
        finally:
            del window
        if not perform(board, panel, chosen):
            return
