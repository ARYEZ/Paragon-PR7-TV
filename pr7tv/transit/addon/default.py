# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

The script entry point: opens the control panel.

Also the RunScript() surface, so a slot can be sent from a keymap or a
favourite without opening the menus at all:

    RunScript(script.paragon.transit,action=send,slot=1,to=office)
    RunScript(script.paragon.transit,action=send,slot=1,to=all)

And the Settings screen's "Add a box by its address...", which asks
"Add another box?" after each one:

    RunScript(script.paragon.transit,action=add)

And how every box is doing, the Settings screen's "Box status" button:

    RunScript(script.paragon.transit,action=status)

A send started this way still shows its confirmation. The point of a shortcut
is skipping the menus, not skipping the question about overwriting a box.
"""

import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), 'resources', 'lib'))

import addon_utils as utils          # noqa: E402
import gui                           # noqa: E402
import places as places_lib          # noqa: E402
import speed_dial                    # noqa: E402
from transit import ParagonTransit   # noqa: E402

ALL = 'all'


def parse_args(argv):
    """RunScript arguments as a dict. Everything after the script name."""
    found = {}
    for argument in argv[1:]:
        if '=' not in argument:
            continue
        key, value = argument.split('=', 1)
        found[key.strip().lower()] = value.strip()
    return found


def slot_index(raw):
    """A 1-based slot number as a 0-based index, or None."""
    try:
        number = int(raw)
    except (TypeError, ValueError):
        return None
    if number < 1 or number > places_lib.SLOT_COUNT:
        return None
    return number - 1


def send(app, panel, args):
    """Handle action=send: copy from this box to a named one, or to all."""
    index = slot_index(args.get('slot'))
    if index is None:
        utils.force_notify('slot must be 1 to %d' % places_lib.SLOT_COUNT)
        return False

    where = (args.get('to') or '').strip().lower()
    if where == ALL:
        panel.sync_everywhere(index)
        return True

    host = app.host_by_id(where)
    if host is None:
        utils.force_notify('There is no box called "%s"' % where)
        return False
    panel.sync_slot(index, app.local_host(), host)
    return True


def fetch(app, panel, args):
    """Handle action=get: copy from a named box onto this one.

    No from=all. Three boxes copied into one folder would overwrite each
    other and the winner would be whichever finished last, which is not
    something to put behind one button.
    """
    index = slot_index(args.get('slot'))
    if index is None:
        utils.force_notify('slot must be 1 to %d' % places_lib.SLOT_COUNT)
        return False

    where = (args.get('from') or '').strip().lower()
    if where == places_lib.LOCAL_ID:
        utils.force_notify('from= must be another box, not this one')
        return False
    host = app.host_by_id(where)
    if host is None:
        utils.force_notify('There is no box called "%s"' % where)
        return False
    panel.sync_slot(index, host, app.local_host())
    return True


def main(argv):
    """Run, with the skin told Transit is on screen for as long as it is.

    Cleared in a finally, so an error part-way through does not leave every
    other add-on's menus drawn over Transit's background.
    """
    utils.mark_running()
    try:
        run(argv)
    finally:
        utils.clear_running()


def run(argv):
    app = ParagonTransit()
    panel = gui.ControlPanel(app)
    args = parse_args(argv)

    action = (args.get('action') or '').strip().lower()
    if action == 'send':
        send(app, panel, args)
    elif action == 'get':
        fetch(app, panel, args)
    elif action == 'menu':
        panel.run()
    elif action == 'add':
        panel.add_boxes_by_address()
    elif action == 'status':
        panel.status_menu()
    elif action == 'network':
        panel.network_menu()
    elif action:
        utils.force_notify('Unknown action "%s"' % action)
    elif utils.get_int('start_view', 0) == 1:
        panel.run()
    else:
        speed_dial.run(app, panel)


if __name__ == '__main__':
    main(sys.argv)
