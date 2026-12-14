# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

The background half: watches the network -- the router, the internet, DNS,
other devices such as the NAS, and the Kodi boxes -- once a minute. It says
so when something goes offline, every few minutes until it is back, and
keeps a history of what dropped and when (network.py).

Started by Kodi at login (the xbmc.service extension in addon.xml) and
stopped when Kodi asks it to. It runs on this box, the one Transit is
installed on, so Kodi has to be running here for the alerts to come.

The rules about what is worth a notification are in alerts.py, and what to
check and what a failure means in network.py. This is only the loop: wait,
read the settings, run a round.
"""

import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), 'resources', 'lib'))

import xbmc                          # noqa: E402

import addon_utils as utils          # noqa: E402
import alerts                        # noqa: E402
import network                       # noqa: E402
from transit import ParagonTransit   # noqa: E402

# The network, and the other boxes, are often still coming up when Kodi
# logs in. Pinging straight away would greet every start with an alert.
STARTUP_SECONDS = 30


def notify(message):
    """An alert, shown even with Transit's notifications switched off --
    those are about copies finishing; this is something being down."""
    utils.force_notify(message, millis=alerts.ALERT_MILLIS)


def check(watch, history, clock=alerts.now):
    """One round: re-read the settings, then check what they ask for.

    Alerts and the network history are switched separately: with both off
    there is nothing to do, and with either on the whole network is checked,
    since an internet alert needs the router's answer to know it is the
    internet's fault.
    """
    utils.refresh_settings()
    alerting = utils.get_bool('offline_alerts', True)
    recording = utils.get_bool('network_history', True)
    if not alerting:
        # Switched off: forget what was down, so switching back on starts
        # clean rather than with a reminder about an old outage.
        watch.forget_all_but(set())
    if not alerting and not recording:
        return []
    watch.remind_seconds = alerts.remind_seconds()
    history.days = max(utils.get_int('history_days',
                                     network.DEFAULT_KEEP_DAYS), 1)
    try:
        return network.check_round(watch, history, ParagonTransit().places,
                                   clock(), notify, alerting, recording)
    except Exception as exc:
        # The service must outlive one bad round, or the alerts stop for
        # good on the first unexpected answer.
        utils.log('Network check: %s' % exc, xbmc.LOGERROR)
        return []


def run(monitor=None, clock=alerts.now, history=None):
    monitor = monitor or xbmc.Monitor()
    watch = alerts.Watch()
    history = history or network.History()
    if monitor.waitForAbort(STARTUP_SECONDS):
        return
    while not monitor.abortRequested():
        check(watch, history, clock)
        if monitor.waitForAbort(alerts.CHECK_SECONDS):
            break


if __name__ == '__main__':
    run()
