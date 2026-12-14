# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

Python 2.7 / Python 3 compatibility shims.

Kodi 17.6 (Krypton) ships Python 2.7, so this add-on's baseline is 2.7 syntax:
no f-strings, no keyword-only arguments, no annotations. Everything that moved
between the two versions is funnelled through this module so the rest of the
code can stay version-agnostic and the tree can be re-targeted at Kodi 19+ by
changing addon.xml alone.

This is a deliberately smaller copy of the file of the same name in Paragon
Home. Copies go through Kodi's virtual filesystem and speak to no network
service, so the HTTP-server half of that file has nothing to do here. The
urllib half does, since 3.8.0: reboot.py sends one JSON-RPC request to a box
after a copy, and these are the names it needs.
"""

import sys

PY2 = sys.version_info[0] == 2

if PY2:  # pragma: no cover - exercised on Kodi 17.6 only
    string_types = (str, unicode)  # noqa: F821 - `unicode` only exists on PY2
    text_type = unicode  # noqa: F821
    from urllib2 import Request, urlopen, HTTPError, URLError  # noqa: F401
    from httplib import HTTPException  # noqa: F401
else:
    string_types = (str,)
    text_type = str
    from urllib.request import Request, urlopen  # noqa: F401
    from urllib.error import HTTPError, URLError  # noqa: F401
    from http.client import HTTPException  # noqa: F401

__all__ = ['PY2', 'string_types', 'text_type', 'to_text', 'to_bytes',
           'Request', 'urlopen', 'HTTPError', 'URLError', 'HTTPException']


def to_text(value, encoding='utf-8'):
    """Return `value` as the native text type, decoding bytes if needed.

    The one that matters here: Kodi hands back file and folder names as byte
    strings on Python 2, and those names go into paths and onto the screen.
    """
    if isinstance(value, bytes):
        return value.decode(encoding, 'replace')
    if isinstance(value, string_types):
        return value
    return text_type(value)


def to_bytes(value, encoding='utf-8'):
    """Return `value` as bytes, encoding text if needed."""
    if isinstance(value, bytes):
        return value
    if not isinstance(value, string_types):
        value = text_type(value)
    return value.encode(encoding, 'replace')
