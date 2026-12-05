# -*- coding: utf-8 -*-
"""Minimal xbmcaddon stub backed by a plain dict of settings."""

import os
import re
import tempfile

SETTINGS = {}
OPENED_SETTINGS = []

# Settings belonging to *other* add-ons, keyed by add-on id. Kodi keeps each
# add-on's settings to itself and raises for one that is not installed, so a
# stub that answered for any id could not tell "Paragon TV is not here" from
# "Paragon TV has nothing set".
FOREIGN = {}
PROFILES = {}
PATHS = {}

# The add-on's own folder, which is what Kodi reports for 'path' -- the
# directory holding addon.xml, not the tests beside it. It pointed one level
# short until the web remote needed to find the font files shipped under
# resources/, which nothing off-device had ever read before.
_PATH = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_PROFILE = os.path.join(tempfile.gettempdir(), 'paragon-tv-test-profile')

_INFO = {
    'id': 'script.paragontv',
    'name': 'Paragon TV',
    'path': _PATH,
    'profile': _PROFILE,
    'version': '1.0.0',
}


_DEFAULTS = {}


def _settings_defaults():
    """The default= values out of resources/settings.xml.

    Kodi hands an add-on the declared default for any setting the user has
    never touched, so code can say int(getSetting("timer_amount")) on a fresh
    install and mean it. A stub that answers "" instead makes perfectly good
    add-on code look broken -- which is exactly how it looked the first time
    a test tried to import service.py.
    """
    if _DEFAULTS:
        return _DEFAULTS
    settings = os.path.join(_PATH, 'resources', 'settings.xml')
    try:
        handle = open(settings, 'r')
        try:
            raw = handle.read()
        finally:
            handle.close()
    except (OSError, IOError):
        return _DEFAULTS
    for match in re.finditer(r'<setting\b([^>]*)>', raw):
        attrs = match.group(1)
        found_id = re.search(r'\bid="([^"]*)"', attrs)
        found_default = re.search(r'\bdefault="([^"]*)"', attrs)
        if found_id and found_default:
            _DEFAULTS[found_id.group(1)] = found_default.group(1)
    return _DEFAULTS


def reset(defaults=None):
    """Clear settings between tests."""
    SETTINGS.clear()
    _DEFAULTS.clear()
    if defaults:
        SETTINGS.update(defaults)
    FOREIGN.clear()
    PROFILES.clear()
    PATHS.clear()
    del OPENED_SETTINGS[:]


def install(addon_id, settings=None, profile=None, path=None):
    """Pretend another add-on is installed, with the settings given.

    `profile` is its saved-data folder, which Kodi gives every add-on and
    which is how one add-on can find what another left behind.
    """
    FOREIGN[addon_id] = dict(settings or {})
    if profile is not None:
        PROFILES[addon_id] = profile
    if path is not None:
        PATHS[addon_id] = path
    return FOREIGN[addon_id]


class Addon(object):
    # Kodi's own signature is Addon([id]), and Paragon TV calls it that way
    # by keyword throughout -- so the parameter is named for the API rather
    # than for the builtin it shadows.
    def __init__(self, id=None):  # noqa: A002 - matches the Kodi binding
        self._id = id or _INFO['id']
        if self._id != _INFO['id'] and self._id not in FOREIGN:
            # What Kodi does for an add-on that is not installed.
            raise RuntimeError('Addon "%s" is not installed' % self._id)

    @property
    def _store(self):
        if self._id == _INFO['id']:
            return SETTINGS
        return FOREIGN[self._id]

    def getAddonInfo(self, key):
        if self._id != _INFO['id']:
            if key == 'id':
                return self._id
            if key == 'profile':
                return PROFILES.get(self._id, '')
            if key == 'path':
                return PATHS.get(self._id, '')
            return ''
        return _INFO.get(key, '')

    def getSetting(self, setting_id):
        if setting_id in self._store:
            return self._store[setting_id]
        # Never touched by the user, so Kodi answers with what settings.xml
        # declares. Only for this add-on: another add-on's defaults are not
        # ours to read.
        if self._id == _INFO['id']:
            return _settings_defaults().get(setting_id, '')
        return ''

    def setSetting(self, setting_id, value):
        self._store[setting_id] = value

    def openSettings(self):
        OPENED_SETTINGS.append(self._id)

    def getLocalizedString(self, string_id):
        return str(string_id)
