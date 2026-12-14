# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

Saying so when a box goes offline, and going on saying so until it is back.

service.py checks the network once a minute -- the router, the internet,
DNS, other devices and the Kodi boxes (network.py) -- and hands each result
to a Watch, which decides what is worth a notification. The rules live here, apart from
the service loop, so they can be tested against a clock that is not a real
one:

  * Offline means two missed pings in a row, not one. A single miss is as
    often a busy box or a dropped packet as a box that is off, and alerting
    on it would mean "offline" then "back online" a minute later.
  * Once offline, said again every few minutes -- five unless the settings
    say otherwise -- with the downtime so far, until the box answers. One
    notification is easy to miss across a room; the point is that it is not
    missed, which is also why each stays up for half a minute.
  * Back online is said once, with the total downtime.

  "Office is offline"
  "Office is still offline: Current Downtime 6 minutes"
  "Office is back online: Total Downtime 13 minutes"

Why a box is down is not on screen: it goes to kodi.log, and Box status
shows it.
  * A box Transit has just rebooted is left out until its grace runs out.
    It is meant to be off, and an alert about it would be noise.
"""

import time

import addon_utils as utils

# Pings before a box counts as offline, and how often the service pings.
MISSES_TO_ALERT = 2
CHECK_SECONDS = 60
DEFAULT_REMIND_MINUTES = 5

# Half a minute on screen. Eight seconds was too easy to miss across a room,
# and a box being down is the one notification that must not be.
ALERT_MILLIS = 30000


def _count(number, unit):
    return '%d %s%s' % (number, unit, '' if number == 1 else 's')


def minutes(seconds):
    """A length of time in words, for reading from the sofa:
    "1 minute", "6 minutes", "1 hour 5 minutes", "2 hours"."""
    total = max(int(seconds // 60), 1)
    hours, mins = divmod(total, 60)
    if hours and mins:
        return '%s %s' % (_count(hours, 'hour'), _count(mins, 'minute'))
    if hours:
        return _count(hours, 'hour')
    return _count(mins, 'minute')


class _Box(object):
    """What the watch remembers about one box between pings."""

    def __init__(self):
        self.misses = 0
        self.first_miss = None   # when the run of misses began
        self.alerted = False     # whether "offline" has been said
        self.last_alert = None


class Watch(object):
    """Turns pings into the notifications worth showing."""

    def __init__(self, remind_seconds=DEFAULT_REMIND_MINUTES * 60,
                 misses_to_alert=MISSES_TO_ALERT):
        self.remind_seconds = remind_seconds
        self.misses_to_alert = misses_to_alert
        self.boxes = {}

    def observe(self, box_id, name, up, why, now, grace_until=0):
        """One ping's result for one box. The message to show, or None."""
        box = self.boxes.setdefault(box_id, _Box())

        if up:
            message = None
            if box.alerted:
                message = '%s is back online: Total Downtime %s' % (
                    name, minutes(now - box.first_miss))
            self.boxes[box_id] = _Box()
            return message

        if now < grace_until:
            # Rebooted on purpose: not counted, so the grace running out
            # does not leave a box one ping away from an alert it never
            # earned while it was meant to be off.
            self.boxes[box_id] = _Box()
            return None

        box.misses += 1
        if box.first_miss is None:
            box.first_miss = now
        if box.misses < self.misses_to_alert:
            return None

        # Plain on screen; why a box is down goes to the log (network.check_round) and
        # to Box status, which have the room for it.
        if not box.alerted:
            box.alerted = True
            box.last_alert = now
            return '%s is offline' % name
        if now - box.last_alert >= self.remind_seconds:
            box.last_alert = now
            return '%s is still offline: Current Downtime %s' % (
                name, minutes(now - box.first_miss))
        return None

    def forget_all_but(self, box_ids):
        """Drop boxes that are no longer set up, so a deleted box goes quiet."""
        for box_id in list(self.boxes):
            if box_id not in box_ids:
                del self.boxes[box_id]


def remind_seconds():
    """The reminder interval from the settings, in seconds; never under one
    minute, since the service only pings once a minute anyway."""
    return max(utils.get_int('alert_minutes', DEFAULT_REMIND_MINUTES), 1) * 60


def now():
    return time.time()
