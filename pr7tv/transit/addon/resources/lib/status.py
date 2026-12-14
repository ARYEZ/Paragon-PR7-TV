# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

How each box is doing: up or down, what it is playing, and how it is keeping.

Asked over the same JSON-RPC remote control a reboot goes by, so nothing has
to be installed on a box for it to answer -- only "Allow remote control via
HTTP" switched on, which rebooting needs already. Kodi has an answer for each
of these:

  * up at all                JSONRPC.Ping
  * which Kodi               Application.GetProperties (version)
  * what is playing          Player.GetActivePlayers, then Player.GetItem
  * free space, uptime,      XBMC.GetInfoLabels, which hands back the same
    memory, temperature      strings Kodi's own System Info screen shows

The boxes are asked all at once, a thread each. A box that is off takes the
whole timeout to say so, and asking one after another would make three of
them a fifteen-second wait for a screen that should take a moment.
"""

import threading

import xbmc

import reboot
from places import LOCAL_ID

# Kodi's info labels for the details screen, as (label, what to call it).
# Their values come back already formatted -- "112.4 GB", "2 days, 3 hours"
# -- and in the box's own language, so they are shown as given.
INFO_LABELS = (
    ('System.FreeSpace', 'Free space'),
    ('System.Uptime', 'Up for'),
    ('System.Memory(free)', 'Free memory'),
    ('System.CPUTemperature', 'CPU temperature'),
)


# Names that always mean the machine asking.
LOOPBACK = ('127.0.0.1', 'localhost', '::1')


def own_addresses():
    """The addresses this machine answers to, as far as Kodi knows."""
    found = set(LOOPBACK)
    try:
        address = xbmc.getIPAddress()
    except Exception:
        address = ''
    if address:
        found.add(address)
    return found


def is_this_machine(host, mine=None):
    """Whether a box in the list is in fact the machine Transit runs on.

    A box list copied from another install names that install's boxes, and
    this one is usually among them -- 10.0.0.99 is "Office" in the list made
    on the Windows machine, and Transit on 10.0.0.99 is running on Office.
    Pinging itself is harmless and says nothing: if this machine were down,
    nothing would be running to say so.
    """
    address = reboot.address_of(host)
    if address is None:
        return False
    return address.lower() in (mine if mine is not None else own_addresses())


def others(hosts):
    """The boxes in `hosts` that are neither this box's own entry nor this
    machine under another name, in the order given."""
    mine = own_addresses()
    return [host for host in hosts or []
            if host.get('id') != LOCAL_ID and not is_this_machine(host, mine)]


class BoxStatus(object):
    """What one box said, or why it said nothing."""

    def __init__(self, host):
        self.host = host
        self.name = (host or {}).get('name') or (host or {}).get('id') or ''
        self.online = False
        self.why = ''            # why it is not online, in a person's words
        self.version = ''        # "17.6"
        self.playing = ''        # "The Office S02E05 The Dundies", or ''
        self.info = []           # [(what, value)] in INFO_LABELS order

    def summary(self):
        """The one line the list shows for this box."""
        if not self.online:
            return 'Offline - %s' % self.why if self.why else 'Offline'
        if self.playing:
            return 'Online - Playing %s' % self.playing
        return 'Online - Idle'

    def details(self):
        """Every line the box's own screen shows, top to bottom."""
        if not self.online:
            return ['Offline - %s' % self.why if self.why else 'Offline']
        lines = ['Online%s' % (' - Kodi %s' % self.version
                               if self.version else '')]
        lines.append('Playing %s' % self.playing if self.playing
                     else 'Nothing playing')
        lines.extend('%s: %s' % (what, value) for what, value in self.info)
        return lines


def _version(result):
    version = (result or {}).get('version') if isinstance(result, dict) else None
    if not isinstance(version, dict):
        return ''
    major, minor = version.get('major'), version.get('minor')
    if major is None:
        return ''
    return '%s.%s' % (major, minor) if minor is not None else '%s' % major


def describe_item(item):
    """What is playing, as a person would say it. '' if nothing useful.

    An episode reads as the show, its number and its title; a song as the
    artist and the title; anything else -- a film, a channel, a stream -- by
    the name Kodi gives it.
    """
    if not isinstance(item, dict):
        return ''
    title = item.get('title') or ''
    label = item.get('label') or ''
    if item.get('type') == 'episode' and item.get('showtitle'):
        season, episode = item.get('season'), item.get('episode')
        number = ''
        if isinstance(season, int) and isinstance(episode, int) \
                and season >= 0 and episode >= 0:
            number = ' S%02dE%02d' % (season, episode)
        return ('%s%s %s' % (item['showtitle'], number, title or label)).strip()
    artist = item.get('artist')
    if item.get('type') == 'song' and artist:
        who = ', '.join(artist) if isinstance(artist, list) else '%s' % artist
        return '%s - %s' % (who, title or label)
    return title or label


def check(host, port=reboot.DEFAULT_PORT, username='', password=''):
    """Ask one box how it is. Always a BoxStatus, never an exception.

    The ping decides online or not, and its reason is the one shown. The rest
    are extras: a box that answers the ping and then not a question is still
    online, with less to say.
    """
    status = BoxStatus(host)
    ok, _result, why = reboot.call(host, 'JSONRPC.Ping', None, port,
                                   username, password)
    if not ok:
        status.why = why
        return status
    status.online = True

    def ask(method, params=None):
        ok, result, _why = reboot.call(host, method, params, port, username,
                                       password)
        return result if ok else None

    status.version = _version(ask('Application.GetProperties',
                                  {'properties': ['version']}))

    players = ask('Player.GetActivePlayers')
    if isinstance(players, list) and players:
        playerid = (players[0] or {}).get('playerid')
        found = ask('Player.GetItem', {
            'playerid': playerid,
            'properties': ['title', 'showtitle', 'season', 'episode',
                           'artist']})
        status.playing = describe_item((found or {}).get('item')
                                       if isinstance(found, dict) else None)

    labels = ask('XBMC.GetInfoLabels',
                 {'labels': [label for label, _what in INFO_LABELS]})
    if isinstance(labels, dict):
        status.info = [(what, labels[label]) for label, what in INFO_LABELS
                       if labels.get(label)]
    return status


def in_parallel(ask, items, failed):
    """ask(item) for every item at once, a thread each. Answers in order.

    `failed(item, exc)` stands in for an answer that raised, so one box going
    wrong is reported rather than taking the others down with it.
    """
    items = list(items or [])
    found = [None] * len(items)

    def one(index, item):
        try:
            found[index] = ask(item)
        except Exception as exc:  # a thread must not die unreported
            found[index] = failed(item, exc)

    threads = [threading.Thread(target=one, args=(index, item))
               for index, item in enumerate(items)]
    for thread in threads:
        thread.daemon = True
        thread.start()
    for thread in threads:
        thread.join()
    return found


def check_all(hosts, port=reboot.DEFAULT_PORT, username='', password=''):
    """Ask every box at once. BoxStatus for each, in the order given."""
    def failed(host, exc):
        status = BoxStatus(host)
        status.why = 'checking it failed: %s' % exc
        return status

    return in_parallel(
        lambda host: check(host, port, username, password), hosts, failed)
