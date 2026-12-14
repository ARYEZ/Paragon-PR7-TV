# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

The interactive control panel.

Built from the stock Kodi dialogs rather than a custom window, for the reason
Paragon Home gives for the same choice: on Krypton a custom skin file has to
be maintained per resolution and per skin, and none of that buys anything for
what is a short list of folders and a confirmation.

There is a second reason here. A pane on each side is what you need when you
are hunting for a folder -- and four numbered slots mean there is nothing to
hunt for, so the whole job reduces to "which slot, and to which box". That is
two questions, which is a menu.
"""

import time

import xbmcgui

import addon_utils as utils
import network
import places as places_lib
import reboot
import status as status_lib
import transfer

BACK = -1

# Rows in the slot picker that are not folder names. Sentinels rather than
# magic strings: a folder really could be called "Type it instead...", and an
# identity check cannot be fooled by one that is.
CLEAR_SLOT = object()
TYPE_SLOT = object()
NEW_FOLDER = object()
MIRROR_SLOT = object()
RENAME_SLOT = object()
ELSEWHERE = object()
UNPIN_SLOT = object()
BROWSE_BASE = object()
ADDRESS_BASE = object()
USE_HERE = object()
GO_UP = object()

# What an address becomes when it is given without one. SMB is the protocol
# every Kodi box already publishes -- LibreELEC ships a samba.conf with a
# dozen shares in it -- so a bare 10.0.0.99 means that.
ADDRESS_PREFIX = 'smb://'

# The three ways of starting a box's Kodi again, as (what it failed to do,
# what the notification says it is doing).
STARTING_AGAIN = {
    reboot.RELOAD: ('reload the skin', 'Reloading the skin on'),
    reboot.REBOOT: ('reboot', 'Rebooting'),
}

# How long a skin reload is given before Transit's "Skin reloaded" toast is
# sent to the box. A toast that arrives while the skin is still being rebuilt
# is rebuilt with it, and comes up blank.
RELOAD_SETTLE_MS = 3000

# Settings - Reload and reboot - "After sending to a box": the order of the
# values in settings.xml.
REBOOT_ASK = 0
REBOOT_NEVER = 1

# Dialog().browse's "show and get a directory" mode, with the share set Kodi's
# own Add Source uses. Between them they give the file browser as it appears
# under Settings - Media - Add source: local disks, and the network
# neighbourhood with every share each box publishes.
BROWSE_DIRECTORY = 0
BROWSE_SHARES = 'files'


def _dialog():
    return xbmcgui.Dialog()


def address_root(address):
    """The top of a box, from its address as typed. None if nothing was typed.

    A bare address is taken as SMB, the protocol every Kodi box already
    publishes. Anything with a scheme is used as given, so sftp://root@box and
    nfs://box still work.
    """
    address = (address or '').strip()
    if not address:
        return None
    root = address if '://' in address else ADDRESS_PREFIX + address
    if not root.endswith('/'):
        root += '/'
    return root


def join_names(names):
    """"Office", "Office and Kitchen", "Office, Kitchen and Bedroom"."""
    names = list(names)
    if len(names) < 2:
        return ''.join(names)
    return '%s and %s' % (', '.join(names[:-1]), names[-1])


def _select(heading, options):
    """Wrapper around Dialog().select that returns BACK when cancelled."""
    if not options:
        return BACK
    return _dialog().select(heading, options)


class ControlPanel(object):
    """Drives the nested dialog menus."""

    def __init__(self, app):
        self.app = app

    # -- entry point -------------------------------------------------------

    def run(self):
        while True:
            if self.main_menu() == BACK:
                return

    def main_menu(self):
        """The five slots, and where each one would send.

        The version is in the heading on purpose: the add-on is normally
        installed as a git clone and updated with `git pull`, and this is the
        quickest way to confirm which version is actually running.
        """
        local = self.app.local_host()
        rows = []
        for index in range(places_lib.SLOT_COUNT):
            rows.append((self._slot_label(local, index),
                         lambda i=index: self.slot_menu(i)))
        rows.append(('Box status...', self.status_menu))
        rows.append(('Network...', self.network_menu))
        rows.append(('Boxes and slots...', self.places_menu))
        rows.append(('Settings', utils.open_settings))

        choice = _select('%s %s' % (utils.ADDON_NAME, utils.ADDON_VERSION),
                         [label for label, _handler in rows])
        if choice == BACK:
            return BACK
        rows[choice][1]()
        return None

    def _slot_label(self, host, index):
        entry = places_lib.slot(host, index)
        if entry is None:
            return '%d  (not set)' % (index + 1)
        targets = places_lib.pairs(self.app.places, index,
                                   places_lib.LOCAL_ID)
        if not targets:
            return '%d  %s  (nowhere to send it)' % (index + 1, entry['name'])
        if len(targets) == 1:
            return '%d  %s  to %s' % (index + 1, entry['name'],
                                      targets[0][1]['name'])
        return '%d  %s  to %d boxes' % (index + 1, entry['name'],
                                        len(targets))

    def slot_menu(self, index, host_id=None):
        """What can be done with one slot number, from one box's side.

        `host_id` is the end it was opened from: the left column of the speed
        dial is this box and the right column is whichever box it is showing.
        It decides which end "what is in it" looks at and which box the setup
        row edits, and nothing else -- a copy names both ends whichever side
        you started from, so the copy rows read the same either way.

        Without it the right column opened this box's setup, which is a
        picker full of this box's folders under a heading naming this box.
        """
        while True:
            local = self.app.local_host()
            side = self.app.host_by_id(host_id) or local
            entry = places_lib.slot(local, index)
            rows = []

            if entry is not None:
                targets = places_lib.pairs(self.app.places, index,
                                           places_lib.LOCAL_ID)
                if not places_lib.fetch_only(index):
                    for _source, dest in targets:
                        rows.append(('Send to %s' % dest['name'],
                                     lambda d=dest, s=local:
                                     self.sync_slot(index, s, d)))
                    if len(targets) > 1:
                        rows.append(('Send to all %d boxes' % len(targets),
                                     lambda: self.sync_everywhere(index)))
                # The same pairs read the other way. A slot number names two
                # folders and a copy can run either way between them; only
                # this menu ever assumed which end was the source.
                if places_lib.fetch_only(index):
                    # One file first, and named: this slot's folder is a
                    # box's whole temp -- caches, fonts, scrapers and a
                    # database beside the two logs -- and what anybody comes
                    # here for is kodi.log. The whole folder stays available
                    # underneath rather than being taken away.
                    for _source, other in targets:
                        rows.append(('Get one file from %s' % other['name'],
                                     lambda o=other, d=local:
                                     self.copy_one_file(index, o, d)))
                    for _source, other in targets:
                        rows.append(('Get the whole folder from %s'
                                     % other['name'],
                                     lambda o=other, d=local:
                                     self.sync_slot(index, o, d)))
                else:
                    for _source, other in targets:
                        rows.append(('Get from %s' % other['name'],
                                     lambda o=other, d=local:
                                     self.sync_slot(index, o, d)))
                    rows.append(('One file...',
                                 lambda: self.one_file_menu(index)))
            if places_lib.slot(side, index) is not None:
                rows.append(('What is in it on %s' % side['name'],
                             lambda s=side: self.show_slot(index, s['id'])))

            rows.append(('Set what slot %d points at on %s...'
                         % (index + 1, side['name']),
                         lambda s=side: self.edit_slot(s['id'], index)))

            heading = 'Slot %d on %s%s%s' % (
                index + 1, side['name'],
                '' if entry is None else ' - %s' % entry['name'],
                ' - fetches only' if places_lib.fetch_only(index) else '')
            choice = _select(heading, [label for label, _h in rows])
            if choice == BACK:
                return
            rows[choice][1]()

    # -- one sync ----------------------------------------------------------

    def may_send(self, index, source_host):
        """Whether a copy may leave this box. Says why not, when it may not.

        The log slot only fetches. Everything that copies goes through here
        rather than through the menus that hide the rows, because a menu row
        is not a rule: default.py takes a slot number off a keymap, and the
        speed dial is four buttons with no menu at all.
        """
        if not places_lib.fetch_only(index):
            return True
        if (source_host or {}).get('id') != places_lib.LOCAL_ID:
            return True
        utils.force_notify('Slot %d only fetches. It is the log slot, and '
                           'Kodi holds its own log open.' % (index + 1))
        return False

    def sync_slot(self, index, source_host, dest_host, confirm=True):
        """Copy slot `index` from one box to another. True if it ran.

        Both ends are named by the caller rather than one of them being
        assumed to be this box. A slot number names two folders and the copy
        engine never cared which was which -- fetching a box's logs is the
        same operation as sending it a skin, with the pair read the other way.

        When files reached another box, it offers to reboot it: what was sent
        is not used until Kodi starts again there.
        """
        result = self._copy_slot(index, source_host, dest_host, confirm)
        if result is None:
            return False
        if result.done:
            self.offer_reboot([dest_host])
        return True

    def _copy_slot(self, index, source_host, dest_host, confirm=True):
        """sync_slot without the reboot: the copy's Result, or None.

        Separate so "send to all" can copy to every box first and then ask
        about rebooting them once, rather than once per box.
        """
        if not self.may_send(index, source_host):
            return None

        source = places_lib.slot_path(source_host, index)
        target = places_lib.slot_path(dest_host, index)
        if source is None or target is None:
            utils.force_notify('Slot %d is not set on both ends' % (index + 1))
            return None

        try:
            transfer.check(source, target)
            plan = transfer.survey(source)
        except transfer.TransferError as exc:
            utils.force_notify('%s' % exc)
            return None

        if not plan.count:
            utils.force_notify('There is nothing in %s' % source)
            return None

        name = places_lib.slot(source_host, index)['name']
        if confirm and not self._confirm_direction(name, source_host,
                                                   dest_host, plan):
            return None

        result = self._run_copy(source, target, plan, name, dest_host['name'])
        if result is None:
            return None

        self._report_transfer(result, name, dest_host['name'])
        self._offer_extras(source, target, dest_host['name'])
        return result

    @staticmethod
    def _confirm_direction(name, source_host, dest_host, plan):
        """Ask, naming the direction in words rather than with an arrow.

        The words are the point. On a screen showing two boxes, an arrow is
        the easiest thing in the world to read backwards, and reading this one
        backwards overwrites the wrong box -- so FROM and TO are spelled out,
        on their own lines, with the destination named twice.

        Both ends are named now that a copy can run either way. When the
        destination is this box, the box being overwritten is the one you are
        working on, which is the direction worth being slowest about.
        """
        return _dialog().yesno(
            'Copy %s' % name,
            'FROM  %s' % source_host['name'],
            'TO  %s' % dest_host['name'],
            '%s. Files already on %s will be overwritten.'
            % (transfer.describe(plan), dest_host['name']))

    def _run_copy(self, source, target, plan, name, dest_name):
        """Copy with a progress dialog. None if it could not start."""
        progress = xbmcgui.DialogProgress()
        progress.create('Copying %s' % name, 'to %s' % dest_name)

        def on_progress(done, total, rel):
            progress.update(int(100.0 * done / max(1, total)),
                            'to %s' % dest_name, rel)

        try:
            return transfer.copy_tree(source, target, plan=plan,
                                      on_progress=on_progress,
                                      should_cancel=progress.iscanceled)
        except transfer.TransferError as exc:
            utils.force_notify('%s' % exc)
            return None
        finally:
            progress.close()

    @staticmethod
    def _report_transfer(result, name, dest_name):
        if result.status == transfer.CANCELLED:
            utils.force_notify('Stopped after %d file(s)' % result.done)
        elif result.failed:
            utils.force_notify('%s: %d file(s) copied, %d failed'
                               % (name, result.done, len(result.failed)))
        else:
            utils.notify('%s copied to %s (%d files)'
                         % (name, dest_name, result.done))

    def _offer_extras(self, source, target, dest_name):
        """The "then report" half: show what is there that the source lacks.

        Never deletes on its own. The list is shown, and removing it is a
        second yes -- which is the whole reason a sync can be run without
        thinking about it.
        """
        left_over = transfer.extras(source, target)
        if not left_over:
            return

        shown = left_over[:12]
        listing = '\n'.join(shown)
        if len(left_over) > len(shown):
            listing += '\n...and %d more' % (len(left_over) - len(shown))

        if not _dialog().yesno(
                '%d file(s) only on %s' % (len(left_over), dest_name),
                'These are on %s and not here:' % dest_name,
                listing,
                'Delete them?', nolabel='Leave them', yeslabel='Delete'):
            return

        progress = xbmcgui.DialogProgress()
        progress.create('Deleting from %s' % dest_name)
        try:
            result = transfer.remove(
                target, left_over,
                on_progress=lambda done, total, rel: progress.update(
                    int(100.0 * done / max(1, total)), rel),
                should_cancel=progress.iscanceled)
        finally:
            progress.close()

        if result.failed:
            utils.force_notify('Deleted %d, could not delete %d'
                               % (result.done, len(result.failed)))
        else:
            utils.notify('Deleted %d file(s) from %s'
                         % (result.done, dest_name))

    def sync_everywhere(self, index):
        """Send one slot from this box to every box that has it set.

        Confirmed once, naming every destination, rather than once per box:
        the whole point of this row is not answering the same question three
        times, and the list of names is what makes the one answer safe.

        Outward only, and deliberately so. There is no "get from all": three
        boxes copied into one folder would overwrite each other and the
        winner would be whichever finished last, which is not something to
        offer behind a single yes.
        """
        local = self.app.local_host()
        if not self.may_send(index, local):
            return
        entry = places_lib.slot(local, index)
        targets = places_lib.pairs(self.app.places, index, places_lib.LOCAL_ID)
        if entry is None or not targets:
            utils.force_notify('Slot %d has nowhere to go' % (index + 1))
            return

        names = ', '.join(dest['name'] for _source, dest in targets)
        if not _dialog().yesno(
                'Copy %s' % entry['name'],
                'FROM  %s' % local['name'],
                'TO  %s' % names,
                'Files already on those boxes will be overwritten.'):
            return

        landed = []
        for source, dest in targets:
            result = self._copy_slot(index, source, dest, confirm=False)
            if result is not None and result.done:
                landed.append(dest)
        # One question for every box that got something, after the last copy
        # rather than between them: the same reason there is one "Copy" yes.
        self.offer_reboot(landed)

    # -- one file ----------------------------------------------------------

    def one_file_menu(self, index):
        """Copy a single file out of a slot, in either direction.

        One row on the slot menu rather than a pair per box, because this is
        the rare case: the slot is the unit of a copy nearly always, and a
        menu that listed "get one from" and "send one to" for every box would
        double in length to serve the exception.
        """
        local = self.app.local_host()
        targets = places_lib.pairs(self.app.places, index, places_lib.LOCAL_ID)
        if not targets:
            utils.force_notify('Slot %d is not set on both ends of anything'
                               % (index + 1))
            return

        rows = []
        for _source, other in targets:
            rows.append(('Get one from %s' % other['name'], (other, local)))
        if not places_lib.fetch_only(index):
            for _source, other in targets:
                rows.append(('Send one to %s' % other['name'], (local, other)))

        choice = _select('One file - slot %d' % (index + 1),
                         [label for label, _value in rows])
        if choice == BACK:
            return
        source_host, dest_host = rows[choice][1]
        self.copy_one_file(index, source_host, dest_host)

    def pick_file(self, root):
        """Walk down from `root` and choose one file. Its path under `root`.

        None if nothing was chosen. Folders are listed with a trailing slash
        so a directory and a file of the same name cannot be confused, and
        the walk will not climb above `root` -- the answer has to be
        something inside the slot, since that is what makes it copyable to
        the matching place at the other end.
        """
        here = ''
        while True:
            path = places_lib.join(root, here)
            if path is None:
                return None

            rows = []
            if here:
                rows.append(('Go back up', GO_UP))
            rows.extend(('%s/' % name, ('dir', name))
                        for name in transfer.folders(path))
            rows.extend((name, ('file', name))
                        for name in transfer.files(path))

            if not rows:
                utils.force_notify('There is nothing in %s' % path)
                return None

            choice = _select(path, [label for label, _value in rows])
            if choice == BACK:
                return None
            picked = rows[choice][1]

            if picked is GO_UP:
                here = here.rsplit('/', 1)[0] if '/' in here else ''
                continue

            kind, name = picked
            child = ('%s/%s' % (here, name)) if here else name
            if kind == 'file':
                return child
            here = child

    def copy_one_file(self, index, source_host, dest_host):
        """Pick one file under a slot and copy it to the matching place.

        The file keeps its position within the slot, so temp/kodi.log arrives
        as temp/kodi.log rather than being dropped at the top. That is the
        same pairing the whole add-on runs on, one level down.
        """
        if not self.may_send(index, source_host):
            return False

        source_root = places_lib.slot_path(source_host, index)
        dest_root = places_lib.slot_path(dest_host, index)
        if source_root is None or dest_root is None:
            utils.force_notify('Slot %d is not set on both ends' % (index + 1))
            return False
        if not transfer.reachable(source_root):
            utils.force_notify('%s is not there' % source_root)
            return False

        rel = self.pick_file(source_root)
        if rel is None:
            return False

        source = places_lib.join(source_root, rel)
        target = places_lib.join(dest_root, rel)
        if source is None or target is None:
            utils.force_notify('%s is not a name that can be copied' % rel)
            return False
        source, target = source.rstrip('/'), target.rstrip('/')

        if not _dialog().yesno(
                'Copy %s' % rel.rsplit('/', 1)[-1],
                'FROM  %s' % source_host['name'],
                'TO  %s' % dest_host['name'],
                '%s. Any file already there will be overwritten.'
                % transfer.describe_size(transfer.size_of(source))):
            return False

        result = transfer.copy_file(source, target)
        if result.ok:
            utils.notify('%s copied to %s' % (rel, dest_host['name']))
            self.offer_reboot([dest_host])
        else:
            utils.force_notify('Could not copy %s: %s'
                               % (rel, result.failed[0][1]))
        return result.ok

    def show_slot(self, index, host_id=None):
        """List what is in a slot on one box, for checking before a copy."""
        host = self.app.host_by_id(host_id) or self.app.local_host()
        source = places_lib.slot_path(host, index)
        if source is None:
            return
        try:
            plan = transfer.survey(source)
        except transfer.TransferError as exc:
            utils.force_notify('%s' % exc)
            return
        _select('%s - %s' % (source, transfer.describe(plan)),
                sorted(plan.rels()) or ['(empty)'])

    # -- restarting and rebooting ------------------------------------------

    @staticmethod
    def rebootable(hosts):
        """The boxes in `hosts` a reload or reboot can be sent to, each once.

        Never this box: it is the one running the copy, and it is as often as
        not the Windows machine.
        Nor a box with no address in its folder.
        """
        found = []
        seen = set()
        for host in hosts or []:
            host_id = (host or {}).get('id')
            if not host_id or host_id == places_lib.LOCAL_ID or host_id in seen:
                continue
            if reboot.address_of(host) is None:
                continue
            seen.add(host_id)
            found.append(host)
        return found

    def offer_reboot(self, hosts):
        """After a copy: offer to start Kodi again where it went. Names that took.

        A list rather than a yes/no, because there are two answers besides
        "not now" and Krypton's yes/no has two buttons. Reloading the skin is
        first: pushing skin.paragon is what Transit is mostly for, and a skin
        needs no more than F5. Reboot is next, for an add-on, whose Python
        Kodi keeps imported. Backing out is "not now". One question however
        many boxes, naming them all, for the reason sync_everywhere asks once.
        """
        if utils.get_int('reboot_after', REBOOT_ASK) == REBOOT_NEVER:
            return []
        boxes = self.rebootable(hosts)
        if not boxes:
            return []
        names = join_names([box['name'] for box in boxes])
        rows = [('Reload the skin on %s  (instant)' % names, reboot.RELOAD),
                ('Reboot %s  (about a minute)' % names, reboot.REBOOT),
                ('Not now', None)]
        choice = _select('%s %s the new files'
                         % (names, 'has' if len(boxes) == 1 else 'have'),
                         [label for label, _method in rows])
        if choice == BACK or rows[choice][1] is None:
            return []
        return self.start_again(boxes, rows[choice][1])

    def reload_box(self, host_id):
        """A box's own "Reload the skin" row. True if it went.

        Not asked about first, unlike a reboot: a reload stops nothing
        that is playing and leaves the box where it was, so a press by
        mistake costs a blink.
        """
        boxes = self.rebootable([self.app.host_by_id(host_id)])
        return bool(boxes) and bool(self.start_again(boxes, reboot.RELOAD))

    def reboot_box(self, host_id):
        """A box's own "Reboot" row: ask, then do it. True if it went."""
        return self._one_box(host_id, reboot.REBOOT,
                             'Reboot %s?', 'Takes about a minute.')

    def _one_box(self, host_id, method, heading, line):
        host = self.app.host_by_id(host_id)
        boxes = self.rebootable([host])
        if not boxes:
            return False
        if not _dialog().yesno(heading % host['name'], line,
                               'Anything playing on it will stop.',
                               nolabel='Not now', yeslabel='Yes'):
            return False
        return bool(self.start_again(boxes, method))

    def start_again(self, boxes, method):
        """Reload the skin on, or reboot, each box, and say
        how it went.

        Every failure is said, and why, rather than one "some failed": the
        fix is different for each -- switch remote control on, the password,
        or the box simply being off. Returns the names that took.
        """
        port = utils.get_int('rpc_port', reboot.DEFAULT_PORT)
        username = utils.get_setting('rpc_user', 'kodi')
        password = utils.get_setting('rpc_password', '')
        failed_to, doing = STARTING_AGAIN[method]
        done = []
        for box in boxes:
            if method in reboot.BUILTINS:
                ok, why = reboot.run_builtin(
                    box, method, port, username, password,
                    utils.get_int('event_port', reboot.DEFAULT_EVENT_PORT))
            else:
                ok, why = reboot.send(box, method, port, username, password)
            if ok:
                done.append(box['name'])
                if method == reboot.REBOOT:
                    # Off for a minute on purpose: not something to alert on.
                    utils.mark_rebooting(box['id'], time.time())
            else:
                utils.force_notify('%s did not %s: %s'
                                   % (box['name'], failed_to, why))
        if done:
            utils.notify('%s %s' % (doing, join_names(done)))
        if done and method == reboot.RELOAD:
            self._announce_reload([box for box in boxes
                                   if box['name'] in done],
                                  port, username, password)
        return done

    @staticmethod
    def _announce_reload(boxes, port, username, password):
        """Once the skins are back, say so on each box, with Transit's logo.

        One wait for every box rather than one each: they were all sent their
        reload together. A box that misses the toast is not worth a warning
        here -- its skin has reloaded, which is what was asked for.
        """
        utils.sleep(RELOAD_SETTLE_MS)
        for box in boxes:
            ok, why = reboot.announce_reload(box, port, username, password)
            if not ok:
                utils.debug('No reload toast on %s: %s' % (box['name'], why))

    # -- box status --------------------------------------------------------

    def _rpc_settings(self):
        return (utils.get_int('rpc_port', reboot.DEFAULT_PORT),
                utils.get_setting('rpc_user', 'kodi'),
                utils.get_setting('rpc_password', ''))

    def check_boxes(self, hosts):
        """Ask every box how it is, behind a progress dialog. BoxStatus each.

        A dialog because a box that is off takes the whole timeout to say so,
        and a screen that sits still for five seconds reads as broken.
        """
        progress = xbmcgui.DialogProgress()
        progress.create('Box status', 'Checking %s' % join_names(
            [host['name'] for host in hosts]))
        try:
            return status_lib.check_all(hosts, *self._rpc_settings())
        finally:
            progress.close()

    def status_menu(self):
        """Every other box, up or down, and what it is doing.

        Asked fresh each time the list is shown rather than remembered: the
        reason to open it is to know how things are now.
        """
        while True:
            # Not this machine either, when a copied list names it as a box.
            hosts = status_lib.others(self.app.places)
            if not hosts:
                utils.force_notify('There is no other box set up yet')
                return
            found = self.check_boxes(hosts)
            rows = [('%s  -  %s' % (box.name, box.summary()), box)
                    for box in found]
            rows.append(('Check again', None))
            choice = _select('Box status', [label for label, _box in rows])
            if choice == BACK:
                return
            box = rows[choice][1]
            if box is not None:
                self.box_status_menu(box)

    def box_status_menu(self, box):
        """One box: everything it said, and what can be done to it.

        Always back to the list afterwards, which is then asked again: after
        a reload or a reboot the list should say so.
        """
        rows = [(line, None) for line in box.details()]
        if self.rebootable([box.host]) and box.online:
            rows.append(('Reload the skin on %s' % box.name,
                         lambda: self.reload_box(box.host['id'])))
            rows.append(('Reboot %s' % box.name,
                         lambda: self.reboot_box(box.host['id'])))
        rows.append(('Back to all boxes', None))
        choice = _select(box.name, [label for label, _do in rows])
        if choice == BACK:
            return
        action = rows[choice][1]
        if action is not None:
            action()

    # -- the network -------------------------------------------------------

    def network_menu(self):
        """The router, the internet, DNS, the other devices and the boxes,
        checked now, inside out; and the history of what has dropped."""
        while True:
            progress = xbmcgui.DialogProgress()
            progress.create('Network', 'Checking the router, the internet '
                            'and every device')
            try:
                shot = network.measure(self.app.places)
            finally:
                progress.close()
            lines = network.now_lines(shot, network.diagnose(shot))
            rows = [(line, None) for line in lines]
            rows.append(('History...', self.network_history))
            rows.append(('Check again', None))
            choice = _select('Network', [label for label, _do in rows])
            if choice == BACK:
                return
            action = rows[choice][1]
            if action is not None:
                action()

    def network_history(self):
        """What has dropped, newest first, and where the full log is."""
        history = network.History(
            days=max(utils.get_int('history_days',
                                   network.DEFAULT_KEEP_DAYS), 1))
        now = time.time()
        rows = [(network.describe_event(event, now), None)
                for event in history.newest_first()]
        if not rows:
            rows.append(('Nothing has dropped in the last %d days'
                         % history.days, None))
        rows.append(('Where the full log is', self.network_log_folder))
        choice = _select('Network history', [label for label, _do in rows])
        if choice == BACK:
            return
        action = rows[choice][1]
        if action is not None:
            action()

    @staticmethod
    def network_log_folder():
        """Say where the CSV logs are, as a path and as a network share."""
        _dialog().ok('The full network log',
                     'One CSV a day, every check: %s' % network.folder(),
                     'From a PC: \\\\<this box>\\Userdata\\addon_data\\'
                     'script.paragon.transit\\network',
                     'Kept for %d days' % max(utils.get_int(
                         'history_days', network.DEFAULT_KEEP_DAYS), 1))

    # -- configuring -------------------------------------------------------

    def places_menu(self):
        """The boxes, and the slots on each.

        Box status leads, because this is the menu the speed dial opens when
        the box name is held, and "how are the boxes" is the question asked
        most often from there.
        """
        while True:
            hosts = self.app.places
            rows = [('Box status...', self.status_menu),
                    ('Network...', self.network_menu)]
            rows.extend(('%s  -  %s' % (host['name'], host['base']),
                         lambda h=host: self.host_menu(h['id']))
                        for host in hosts)
            rows.append(('Add a box...', self.add_host))

            choice = _select('Boxes and slots', [label for label, _h in rows])
            if choice == BACK:
                return
            rows[choice][1]()

    def host_menu(self, host_id):
        while True:
            host = self.app.host_by_id(host_id)
            if host is None:
                return
            rows = [(self._slot_label(host, index),
                     lambda i=index: self.edit_slot(host_id, i))
                    for index in range(places_lib.SLOT_COUNT)]
            rows.append(('Change where it points (%s)' % host['base'],
                         lambda: self.edit_base(host_id)))
            if len(self.app.places) > 1:
                rows.append(('Set its slots up like another box...',
                             lambda: self.copy_slots_from(host_id)))
            if self.rebootable([host]):
                rows.append(('Reload the skin on %s' % host['name'],
                             lambda: self.reload_box(host_id)))
                rows.append(('Reboot %s' % host['name'],
                             lambda: self.reboot_box(host_id)))
            if host_id != places_lib.LOCAL_ID:
                rows.append(('Forget this box',
                             lambda: self.app.remove_host(host_id)))

            choice = _select(host['name'], [label for label, _h in rows])
            if choice == BACK:
                return
            rows[choice][1]()
            if self.app.host_by_id(host_id) is None:
                return

    def edit_slot(self, host_id, index):
        """Point one slot at a folder under its box's base.

        Offers what is actually there rather than asking for a name. Typing a
        path with a remote control is the thing the speed dial exists to
        avoid, and making the setup do it once per slot per box is the step
        that stops anyone from setting up the third box.

        Typing stays available underneath, because the list is only one level
        deep and a slot may want something nested -- skin.paragon/media, say.

        A slot that is set can also be renamed. The name is what the window
        shows large and the folder small, so they are the same thing until
        somebody says otherwise -- "The Skin" over skin.paragon reads better
        than skin.paragon twice, but only the user knows that.
        """
        host = self.app.host_by_id(host_id)
        if host is None:
            return
        fixed = places_lib.fixed_slot_for(host, index)
        if fixed is not None:
            utils.force_notify('Slot %d is the %s folder on every box: %s'
                               % (index + 1, fixed['name'].lower(),
                                  places_lib.slot_path(host, index)))
            return
        current = places_lib.slot(host, index)
        # Where this slot hangs off, which is the host's base unless the slot
        # has been pointed somewhere else on the same box. Everything below
        # works against that rather than the host's, so editing a slot that
        # has been moved lists what is where it now is.
        own_base = current.get('base') if current else None
        if current is None:
            # An empty slot with a starting point opens there. Slot 5 on a box
            # added before that existed is empty, and userdata is still where
            # setting it should begin.
            start = places_lib.default_slot_for(host, index)
            if start is not None:
                own_base = start['base']
        base = own_base or (places_lib.base_for(host, current) if current
                            else host['base'])

        rows = []
        mirror = self.mirror_slot(host, index)
        if mirror is not None:
            rows.append(('Create "%s" - same as this box' % mirror['rel'],
                         MIRROR_SLOT))
        if current is not None:
            rows.append(('Rename "%s"...' % current['name'], RENAME_SLOT))
            rows.append(('Clear this slot', CLEAR_SLOT))
        rows.extend((name, name) for name in transfer.folders(base))
        rows.append(('New folder...', NEW_FOLDER))
        rows.append(('Type it instead...', TYPE_SLOT))
        rows.append(('Somewhere else on %s...' % host['name'], ELSEWHERE))
        if own_base:
            rows.append(('Back under %s' % host['base'], UNPIN_SLOT))

        heading = 'Slot %d on %s - %s' % (index + 1, host['name'], base)
        choice = _select(heading, [label for label, _value in rows])
        if choice == BACK:
            return
        value = rows[choice][1]

        if value is CLEAR_SLOT:
            places_lib.set_slot(host, index, None)
            self.app.save_host(host)
            # Clearing goes out as well. A slot with nothing behind it on this
            # box is not a slot the others should still be claiming.
            self.spread_to_the_rest(host, index)
            return

        if value is RENAME_SLOT:
            typed = _dialog().input('What to call slot %d' % (index + 1),
                                    current['name'])
            # A cancelled keyboard keeps the name it had. Emptying it is not
            # a way to clear the slot, and an empty name would only fall back
            # to the folder anyway.
            if typed and typed.strip():
                self.point_slot(host, index, current['rel'],
                                name=typed.strip(), base=own_base)
            return

        if value is MIRROR_SLOT:
            # Carry the name across too. Slot 1 being "The Skin" here almost
            # certainly means the same over there.
            self.point_slot(host, index, mirror['rel'], create=True,
                            name=mirror['name'])
            return

        if value is ELSEWHERE:
            self.slot_elsewhere(host, index, base)
            return

        if value is UNPIN_SLOT:
            # Back to hanging off the box, at the top of its base. Not a clear:
            # the slot keeps its number and its name, which is what the pairing
            # is made of.
            self.point_slot(host, index, '', name=current['name'])
            return

        if value is NEW_FOLDER:
            typed = _dialog().input('New folder under %s' % base)
            if typed:
                self.point_slot(host, index, typed, create=True,
                                base=own_base)
            return

        if value is TYPE_SLOT:
            value = _dialog().input(
                'Folder under %s' % base,
                current['rel'] if current else '')
            # A cancelled keyboard leaves the slot as it was. Clearing one is
            # its own row above, so there is no need to read an empty answer
            # as "delete it" -- and doing so would make backing out of the
            # keyboard destroy the setting.
            if not value:
                return

        self.point_slot(host, index, value, base=own_base)

    def slot_elsewhere(self, host, index, start=None):
        """Point one slot at a folder the box's base cannot reach. True if set.

        A box has one base and every slot hangs off it, which is what makes a
        slot number the unit of a copy rather than four separate paths. It is
        also what stops a slot from reaching anything above that base, and the
        logs are the case where that matters: temp sits beside addons, not
        under it, so slot 4 pointed at kodi.log's folder has nothing to hang
        from and clean_rel refuses the ".." that would climb out.

        Asked for the same way a box's base is, because it is the same
        question about a smaller thing, and the browser is what makes a share
        name something to pick rather than remember.

        The folder chosen is the slot, whole: the rel is empty and the path is
        the base itself. Somewhere nested is reached by choosing it in the
        browser, which is one step rather than a base and then a rel under it.
        """
        current = places_lib.slot(host, index)
        if start is None:
            start = (places_lib.base_for(host, current) if current
                     else host['base'])

        # Where the slot points now, then the box itself. The first is what
        # makes a folder several levels down reachable in a couple of presses:
        # slot 5 starts at userdata and what is wanted is usually inside it.
        # Only a folder with an address in it is offered, because a plain
        # local path is what Kodi's own browser is good at.
        walkable = []
        if places_lib.root_of(start):
            walkable.append(places_lib.clean_base(start))
        walkable.append(places_lib.root_of(host['base']))

        chosen = self.ask_for_base(
            'Where slot %d points on %s' % (index + 1, host['name']), start,
            roots=[root for root in walkable if root])
        if not chosen:
            return False
        # Cleaned into a name of its own, so a refusal can still say what was
        # typed rather than naming the None it came back as.
        base = places_lib.clean_base(chosen)
        if base is None:
            utils.force_notify('"%s" cannot be used as a folder' % chosen)
            return False
        # No name carried over: the name follows the folder, as it does
        # everywhere else here, and renaming is the row above this one.
        return self.point_slot(host, index, '', create=True, base=base)

    def mirror_slot(self, host, index):
        """This box's slot `index`, when it would be something new over there.

        The answer to "what should slot 2 on the office box be" is almost
        always "whatever slot 2 is here" -- that is what pairing by number
        means, and it is the whole reason a slot number is the unit of a copy.
        So it is offered as a row rather than left to be typed from memory,
        which is the same guess that cost an evening on a share name.

        None when there is nothing to offer: this is the local box, the local
        slot is empty, or the folder is already over there and so is in the
        listing anyway.
        """
        if host.get('id') == places_lib.LOCAL_ID:
            return None
        entry = places_lib.slot(self.app.local_host(), index)
        if entry is None:
            return None
        if entry.get('base'):
            # This box's slot points somewhere of its own, so "the same as
            # this box" names a path that belongs to this box. Where the other
            # box keeps the same kind of thing is not something to guess at
            # when the answer overwrites what it lands on.
            return None
        target = places_lib.join(host.get('base'), entry['rel'])
        if target is not None and transfer.reachable(target):
            return None
        return entry

    def point_slot(self, host, index, rel, create=False, name=None,
                   base=None):
        """Point a slot at `rel`, optionally making the folder. True if set.

        `name` is what the window shows large. Without one, an add-on's own
        name is used when the folder is an add-on -- "Paragon Transit" over
        script.paragon.transit -- and the folder's name when it is not. The
        folder itself is never renamed: Kodi finds an add-on by its folder
        being named after its id.

        Creating is the thing the picker cannot do for itself. A slot on a
        destination often names something that is not there yet -- a newly
        written add-on being sent out for the first time -- and until it
        exists there is nothing for the list to offer and nothing but the
        keyboard to reach it with.

        A box that cannot be written to is not an error here. The copy makes
        the folder itself when it runs, so the slot is kept either way and the
        message says which of the two happened.
        """
        if not places_lib.set_slot(host, index, rel, name, base):
            utils.force_notify('%s is not a folder inside %s'
                               % (rel, base or host['base']))
            return False
        if name is None:
            found = transfer.addon_name(places_lib.slot_path(host, index))
            if found:
                places_lib.set_slot(host, index, rel, found, base)
        self.app.save_host(host)
        self.spread_to_the_rest(host, index)
        if not create:
            return True

        target = places_lib.slot_path(host, index)
        if target is None or transfer.reachable(target):
            return True
        if transfer.make_folder(target):
            utils.notify('Created %s on %s' % (rel, host['name']))
        else:
            utils.force_notify('Slot set. %s will be made on %s by the first '
                               'copy' % (rel, host['name']))
        return True

    def spread_to_the_rest(self, host, index):
        """Give the other boxes this slot, when it is the local box's.

        Only from the local box, and only for the three ordinary slots. A
        destination set on its own is somebody naming that one box's folder
        on purpose, and overwriting the others from it would turn a
        deliberate exception into a broadcast.
        """
        if host.get('id') != places_lib.LOCAL_ID:
            return 0
        if not places_lib.follows_local(index):
            return 0

        followed, stranded = places_lib.follow_local(self.app.places, host,
                                                     index)
        for other in self.app.places:
            if other.get('id') != places_lib.LOCAL_ID:
                self.app.save_host(other)

        if stranded:
            # Worth saying rather than leaving a box quietly pointing
            # somewhere else: a slot pinned to a path with no address in it
            # names a folder here and nothing at all over there.
            utils.force_notify('Slot %d could not be set on %s'
                               % (index + 1, ', '.join(stranded)))
        elif followed:
            utils.notify('Slot %d set on %d other box(es)'
                         % (index + 1, followed))
        return followed

    def ask_for_base(self, heading, current='', roots=()):
        """Where a box keeps its files, browsed for or typed. None to cancel.

        Browsing is Kodi's own file dialog -- the one behind Settings - Media
        - Add source -- so it shows the network neighbourhood and every share
        a box actually publishes. That is the point rather than a nicety: a
        base typed from memory is a guess, and a wrong guess fails as
        "Error getting smb://box/share/", which says nothing about the share
        being called something else.

        Typing stays for what browsing cannot reach: a box that is off, or a
        path needing credentials in it.

        `roots` are places on a box already known -- where the slot points now,
        and the top of the box itself. Each is offered as a row of its own, and
        first, because Kodi's browser cannot help there: it shows the machine
        Kodi is running on, so asked where a folder on the office box is it
        answers with this box's drives. Walking from an address asks that box
        directly, which is also the one route that does not need the Windows
        network neighbourhood, and on Windows that is usually broken.
        """
        rows = []
        for root in roots:
            if root and root not in [value for _label, value in rows]:
                rows.append(('Browse %s...' % root, root))
        rows.extend([('Enter an address...', ADDRESS_BASE),
                     ('Browse for it...', BROWSE_BASE),
                     ('Type the whole path...', TYPE_SLOT)])
        choice = _select(heading, [label for label, _value in rows])
        if choice == BACK:
            return None
        picked = rows[choice][1]

        if picked not in (ADDRESS_BASE, BROWSE_BASE, TYPE_SLOT):
            # One of the roots, which is its own path: walk down from it.
            return self.drill_down(picked, heading)

        if picked is ADDRESS_BASE:
            return self.base_from_address(heading)

        if picked is BROWSE_BASE:
            # Kodi's browse hands back whatever default it was given when the
            # user backs out, so a cancel and "picked the same folder" are the
            # same answer here. They mean the same thing to the caller.
            found = _dialog().browse(BROWSE_DIRECTORY, heading, BROWSE_SHARES,
                                     '', False, False, current)
            return found or None

        typed = _dialog().input(heading, current)
        return typed or None

    def base_from_address(self, heading):
        """Ask for a box's address, then walk down it. None to cancel.

        This is the step Kodi's own browse cannot do. That dialog shows the
        sources Kodi already has and whatever its discovery happens to find,
        and there is no way to type an address into it -- the "Add network
        location" entry in Add source is part of a window Python cannot open.
        So a box that is not already a source is unreachable through it, which
        is every box the first time.

        An address without a scheme is taken as SMB. Anything with one is used
        as given, so sftp://root@box and nfs://box still work.
        """
        root = address_root(
            _dialog().input('Address of the box, e.g. 10.0.0.99'))
        if root is None:
            return None
        return self.drill_down(root, heading)

    def drill_down(self, start, heading=''):
        """Pick a folder by walking down from `start`. None to cancel.

        A listdir walk rather than Kodi's file dialog, for the same reason the
        slot picker is one: listdir reaches anything the virtual filesystem
        can read, with nothing to configure first. Asked of an SMB root it
        answers with the box's share list -- which is exactly what was missing
        when a share name had to be guessed.

        The heading is the path itself, so the current position is always on
        screen. There is no way past `start`: this is choosing a base, and a
        walk that could climb above the address it was given would be
        answering a different question.
        """
        here = start
        while True:
            rows = [('Use this folder', USE_HERE)]
            if len(here) > len(start):
                rows.append(('Go back up', GO_UP))
            rows.extend((name, name) for name in transfer.folders(here))

            if len(rows) == 1 and not transfer.reachable(here):
                utils.force_notify('Kodi cannot see %s' % here)

            choice = _select(here, [label for label, _value in rows])
            if choice == BACK:
                return None
            picked = rows[choice][1]

            if picked is USE_HERE:
                return here
            if picked is GO_UP:
                here = here.rstrip('/').rsplit('/', 1)[0] + '/'
            else:
                here = here + picked + '/'

    @staticmethod
    def _warn_if_unreachable(base):
        """Say so now if Kodi cannot see the base, but keep it.

        A wrong base used to save silently and fail later as "Error getting
        smb://box/share/" during a copy, which points at the copy rather than
        at the share name being wrong. Said here, it is next to the thing that
        caused it.

        Kept rather than refused, because a box that is switched off is
        unreachable and its base is still right.
        """
        if not transfer.reachable(base):
            utils.force_notify('Saved, but Kodi cannot see %s at the moment'
                               % base)

    def edit_base(self, host_id):
        host = self.app.host_by_id(host_id)
        if host is None:
            return
        value = self.ask_for_base('Where %s keeps its files' % host['name'],
                                  host['base'],
                                  roots=(places_lib.root_of(host['base']),))
        if not value:
            return
        was = host['base']
        host['base'] = value
        if not self.app.save_host(host):
            host['base'] = was
            utils.force_notify('%s cannot be used as a folder' % value)
            return
        self._warn_if_unreachable(value)

    @staticmethod
    def host_id_for(name):
        """The id a box called `name` is kept under, and named by in RunScript."""
        return ''.join(c for c in name.lower() if c.isalnum()) or 'box'

    def _name_is_free(self, name):
        """Whether a new box may be called `name`. Says so when it may not."""
        if self.app.host_by_id(self.host_id_for(name)) is None:
            return True
        utils.force_notify('There is already a box called %s' % name)
        return False

    def ask_for_new_name(self, example):
        """A name no box has yet, asked until one is given. None to cancel.

        A name that is taken asks again rather than ending the whole add: the
        address, the folder and the box are all still to come, and a clash is
        a typing matter. The keyboard comes back holding what was typed, so
        "Office" becomes "Office 2" with an edit rather than a retype, and the
        heading says why it came back.
        """
        heading = 'What to call this box, e.g. %s' % example
        typed = ''
        while True:
            typed = (_dialog().input(heading, typed) or '').strip()
            if not typed:
                return None
            taken = self.app.host_by_id(self.host_id_for(typed))
            if taken is None:
                return typed
            heading = ('%s is already a box - what to call this one instead?'
                       % taken['name'])

    def add_host(self):
        """Add another box, browsing for it the way Add source does."""
        name = self.ask_for_new_name('Office')
        if not name:
            return
        base = self.ask_for_base('Where %s keeps its files' % name)
        if not base:
            return
        self._add_box(name, base)

    def add_boxes_by_address(self):
        """The Settings button: add boxes by address until told that is all.

        Asked after each box rather than once at the start, because nobody
        knows up front how many boxes they will get through before one turns
        out to be switched off. The boxes added so far are listed with the
        question, so the answer is given against what is already there.

        Asked only after a box was added. Backing out of any step, or a box
        that could not be added, ends it without asking, because backing out
        already said "that is all". A name already taken is not one of those:
        it is asked again, inside the one box being added.
        """
        added = 0
        while self.add_box_by_address():
            added += 1
            names = [host['name'] for host in self.app.places
                     if host.get('id') != places_lib.LOCAL_ID]
            if not _dialog().yesno('Add another box?',
                                   'Boxes so far: %s' % ', '.join(names),
                                   nolabel='Done', yeslabel='Add another'):
                break
        return added

    def add_box_by_address(self):
        """Add one box from its name and address. True if added.

        The two things a person knows about a box without looking anything up
        -- what it is called and where it is -- typed one after the other, and
        then its folder picked by walking that address, the same walk
        "Enter an address..." gives. Nothing about the folder is typed.

        The name is settled before the address is asked for, so a name that is
        already taken is asked again before a walk through the box rather than
        after it.
        """
        name = self.ask_for_new_name('Bedroom')
        if not name:
            return False
        root = address_root(
            _dialog().input('Address of %s, e.g. 10.0.0.35' % name))
        if root is None:
            return False
        base = self.drill_down(root, 'Where %s keeps its files' % name)
        if not base:
            return False
        return self._add_box(name, base)

    def _add_box(self, name, base):
        """Save a new box and set its slots up like the others. True if added."""
        name = name.strip()
        if not self._name_is_free(name):
            return False
        host_id = self.host_id_for(name)
        if not self.app.save_host({'id': host_id, 'name': name,
                                   'base': base, 'slots': []}):
            utils.force_notify('%s cannot be used as a folder' % base)
            return False
        self._warn_if_unreachable(base)

        # Set the new box up like the ones already here rather than asking
        # about it. A box is added in order to send it the same folders as the
        # others, typing them again is the step that stops anyone from setting
        # up the third box, and every slot is one row away from being changed.
        host = self.app.host_by_id(host_id)
        template = self.template_host(host_id)
        copied = places_lib.copy_slots(template, host)
        started = self.start_defaults(host)
        if copied or started:
            self.app.save_host(host)
        if copied:
            utils.notify('%s: %d slot(s) set up like %s'
                         % (name, copied, template['name']))
        return True

    @staticmethod
    def start_defaults(host):
        """Give a box the slots that have a starting point. How many took.

        Only where nothing is there already: a box set up like another one has
        that box's answer, and that is better than the default by definition.
        """
        written = 0
        for index in range(places_lib.SLOT_COUNT):
            if places_lib.slot(host, index) is not None:
                continue
            entry = places_lib.default_slot_for(host, index)
            if entry is None:
                continue
            if places_lib.set_slot(host, index, entry['rel'], entry['name'],
                                   entry['base']):
                written += 1
        return written

    def template_host(self, exclude_id=None):
        """The box a new one's slots are copied from, or None if there is none.

        The most recently added other box, because that is the one a new box
        is most like: the same kind of machine with the same layout, where the
        folders carry over exactly and even a slot pointed outside its base
        can be moved across. This box is the fallback, being the only box
        there is when the second one is added -- and the one most likely to
        differ, since it is as often as not the Windows machine.
        """
        others = [host for host in self.app.places
                  if host.get('id') not in (exclude_id, places_lib.LOCAL_ID)]
        if others:
            return others[-1]
        return self.app.local_host()

    def copy_slots_from(self, host_id):
        """Set one box's slots up like another box's. True if anything took.

        The same thing adding a box does, available afterwards: for a box
        added before the loadout settled, or one seeded from this box when
        another box was the better model.
        """
        host = self.app.host_by_id(host_id)
        if host is None:
            return False
        others = [other for other in self.app.places
                  if other.get('id') != host_id]
        if not others:
            return False

        choice = _select('Set %s up like' % host['name'],
                         [other['name'] for other in others])
        if choice == BACK:
            return False
        template = others[choice]

        copied = places_lib.copy_slots(template, host)
        if not copied:
            utils.force_notify('Nothing on %s fits %s'
                               % (template['name'], host['name']))
            return False
        self.app.save_host(host)
        utils.notify('%s: %d slot(s) set up like %s'
                     % (host['name'], copied, template['name']))
        return True
