# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

Thin wrappers over the Kodi add-on APIs: logging, settings, notifications and
the profile directory the box list is kept in.

A trimmed copy of the file of the same name in Paragon Home, which is where
the directory speed dial was built before it became its own add-on.
"""

import json
import os
import shutil

import xbmc
import xbmcaddon
import xbmcgui

from compat import PY2, to_bytes, to_text

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo('id')
ADDON_NAME = ADDON.getAddonInfo('name')
ADDON_PATH = ADDON.getAddonInfo('path')
ADDON_VERSION = ADDON.getAddonInfo('version')
ADDON_ICON = os.path.join(ADDON_PATH, 'icon.png')


def _translate(path):
    """xbmc.translatePath on Krypton, xbmcvfs.translatePath on Kodi 19+."""
    translate = getattr(xbmc, 'translatePath', None)
    if translate is None:  # pragma: no cover - Kodi 19+ only
        import xbmcvfs
        translate = xbmcvfs.translatePath
    return to_text(translate(path))


PROFILE_PATH = _translate(ADDON.getAddonInfo('profile'))

# Where the speed dial lived before this was an add-on of its own. Kodi keeps
# a folder of saved data per add-on id, so the boxes and slots set up while
# this was a menu inside Paragon Home are sitting in that add-on's folder.
HOME_ADDON_ID = 'script.paragon.home'

# The only file worth taking: Paragon Home's profile is mostly lights.
ADOPTED_FILES = ('places.json',)


def profile_file(name):
    """Absolute path to `name` inside the add-on's profile directory."""
    return os.path.join(PROFILE_PATH, name)


def adopt_from_paragon_home():
    """Take over the boxes and slots set up while this lived in Paragon Home.

    Only ever a copy, and only when there is nothing here yet. Paragon Home's
    copy is left exactly as it was, so an older installation of it keeps
    working and nothing is destroyed if this goes wrong. Returns the names
    copied.
    """
    if os.path.exists(profile_file('places.json')):
        return []

    try:
        home = xbmcaddon.Addon(HOME_ADDON_ID)
    except Exception:
        # Paragon Home is not installed, which is a perfectly ordinary way for
        # this add-on to be used.
        return []

    source = _translate(home.getAddonInfo('profile'))
    if not os.path.isdir(source):
        return []

    ensure_profile()
    taken = []
    for name in ADOPTED_FILES:
        origin = os.path.join(source, name)
        if not os.path.isfile(origin):
            continue
        try:
            shutil.copyfile(origin, profile_file(name))
            taken.append(name)
        except (OSError, IOError) as exc:
            log('Could not adopt %s from %s: %s' % (name, HOME_ADDON_ID, exc),
                xbmc.LOGERROR)
    if taken:
        log('Adopted %s from %s' % (', '.join(taken), HOME_ADDON_ID))
    return taken


def ensure_profile():
    """Create the profile directory if Kodi has not done so yet."""
    if not os.path.isdir(PROFILE_PATH):
        try:
            os.makedirs(PROFILE_PATH)
        except OSError as exc:
            log('Could not create profile dir %s: %s' % (PROFILE_PATH, exc),
                xbmc.LOGERROR)


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def log(message, level=None):
    """Write to the Kodi log, always prefixed with the add-on id.

    Kodi 19 removed LOGNOTICE, so the default level is resolved at call time
    rather than baked into the signature.
    """
    if level is None:
        level = getattr(xbmc, 'LOGNOTICE', None)
        if level is None:  # pragma: no cover - Kodi 19+ only
            level = xbmc.LOGINFO
    try:
        line = '%s: %s' % (ADDON_ID, to_text(message))
        if PY2:
            # Krypton's xbmc.log wants a byte string; handing it a unicode
            # object with a non-ASCII folder name in it raises. Folder names
            # come off a filesystem, so that is a live case.
            line = to_bytes(line)
        xbmc.log(line, level)
    except Exception:
        # Logging must never be the thing that breaks a copy.
        pass


def debug(message):
    """Log only when the user has switched on verbose logging."""
    if get_bool('debug_logging'):
        log(message, xbmc.LOGDEBUG)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def refresh_settings():
    """Read the settings afresh. For the service, which outlives a change.

    Krypton's Addon object keeps the settings it was made with, so one held
    for days by a background service never sees the alerts being switched
    off. A new one reads them as they are now.
    """
    global ADDON
    try:
        ADDON = xbmcaddon.Addon()
    except Exception as exc:
        log('Could not re-read settings: %s' % exc, xbmc.LOGERROR)


def get_setting(setting_id, default=''):
    try:
        value = ADDON.getSetting(setting_id)
    except Exception:
        return default
    if value is None or value == '':
        return default
    return to_text(value)


def set_setting(setting_id, value):
    try:
        ADDON.setSetting(setting_id, to_text(value))
    except Exception as exc:
        log('Could not write setting %s: %s' % (setting_id, exc),
            xbmc.LOGERROR)


def get_bool(setting_id, default=False):
    value = get_setting(setting_id, '')
    if value == '':
        return default
    return value.lower() == 'true'


def get_int(setting_id, default=0):
    value = get_setting(setting_id, '')
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def open_settings():
    ADDON.openSettings()


def sleep(millis):
    """Wait, the Kodi way: xbmc.sleep keeps Kodi answering while it does."""
    xbmc.sleep(int(millis))


# ---------------------------------------------------------------------------
# Telling the skin this add-on is on screen
# ---------------------------------------------------------------------------

# The Home window lives as long as Kodi does, so a property on it is the one
# place a skin can read while any dialog is up. skin.paragon's select dialog
# reads this one to draw TRANSIT SLOT BG.png behind Transit's menus instead of
# SETTINGS BG.png -- every select list in Kodi shares that dialog, so the
# swap has to be told whose menu it is.
HOME_WINDOW = 10000
RUNNING_PROPERTY = 'ParagonTransit.Running'


def mark_running():
    """Say Transit is on screen, for the skin to dress its menus."""
    try:
        xbmcgui.Window(HOME_WINDOW).setProperty(RUNNING_PROPERTY, 'true')
    except Exception as exc:
        log('Could not mark Transit running: %s' % exc, xbmc.LOGERROR)


# A box Transit has just rebooted is meant to be off for a minute. The
# service is told so, by the same Home window property the skin reads, and
# leaves the box out of its alerts until this many seconds have passed.
REBOOT_GRACE_SECONDS = 300
REBOOTING_PROPERTY = 'ParagonTransit.Rebooting.%s'


def mark_rebooting(box_id, now):
    """Say `box_id` was rebooted on purpose, so going quiet is expected."""
    try:
        xbmcgui.Window(HOME_WINDOW).setProperty(
            REBOOTING_PROPERTY % box_id, '%d' % (now + REBOOT_GRACE_SECONDS))
    except Exception as exc:
        log('Could not mark %s rebooting: %s' % (box_id, exc), xbmc.LOGERROR)


def rebooting_until(box_id):
    """When a box's reboot grace ends, as a time.time(); 0 if it has none."""
    try:
        value = xbmcgui.Window(HOME_WINDOW).getProperty(
            REBOOTING_PROPERTY % box_id)
        return float(value) if value else 0
    except (Exception,):
        return 0


def clear_running():
    """Take the mark down again, so other add-ons' menus look as they did."""
    try:
        xbmcgui.Window(HOME_WINDOW).clearProperty(RUNNING_PROPERTY)
    except Exception as exc:
        log('Could not clear the Transit mark: %s' % exc, xbmc.LOGERROR)


# ---------------------------------------------------------------------------
# User feedback
# ---------------------------------------------------------------------------

def notify(message, heading=None, millis=4000, icon=None):
    """Toast notification, suppressed when the user has turned them off."""
    if not get_bool('show_notifications', True):
        return
    force_notify(message, heading, millis, icon)


def force_notify(message, heading=None, millis=4000, icon=None):
    """Toast notification that ignores the 'show notifications' setting.

    Used for errors the user needs to see even with toasts turned off.
    """
    try:
        xbmcgui.Dialog().notification(
            to_text(heading or ADDON_NAME),
            to_text(message),
            to_text(icon or ADDON_ICON),
            millis,
        )
    except Exception as exc:
        log('Notification failed: %s' % exc, xbmc.LOGERROR)


# ---------------------------------------------------------------------------
# Small JSON store used for the box list
# ---------------------------------------------------------------------------

def read_json(name, default=None):
    """Load `name` from the profile dir, returning `default` on any problem."""
    path = profile_file(name)
    if not os.path.isfile(path):
        return default
    try:
        handle = open(path, 'r')
        try:
            data = handle.read()
        finally:
            handle.close()
        return json.loads(to_text(data))
    except (OSError, IOError, ValueError) as exc:
        log('Could not read %s: %s' % (path, exc), xbmc.LOGERROR)
        return default


def write_json(name, payload):
    """Persist `payload` as JSON in the profile dir. Returns True on success."""
    ensure_profile()
    path = profile_file(name)
    try:
        handle = open(path, 'w')
        try:
            handle.write(json.dumps(payload, indent=4, sort_keys=True))
        finally:
            handle.close()
        return True
    except (OSError, IOError, TypeError) as exc:
        log('Could not write %s: %s' % (path, exc), xbmc.LOGERROR)
        return False
