# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

Reloading the skin on, or rebooting, another box once something has been
copied to it.

A new skin or add-on is copied onto a box as files, and the box does not use
them until Kodi loads them again. So the last step of pushing one out is that,
on every box it went to, two ways:

  * Reload the skin -- ReloadSkin(), what F5 does. Instant, and all a skin
    change needs. A builtin, which JSON-RPC cannot run, so it goes by Kodi's
    EventServer (see run_builtin).
  * Reboot -- System.Reboot over JSON-RPC. The whole machine, about a
    minute: what an add-on needs, since Kodi keeps its Python loaded.

3.9.0 to 3.10.3 had a third, Restart Kodi, between the two. It worked in
the end (RestartApp(), after Application.Quit left Kodi quit), but a reload
covers the skin and a reboot covers the rest, so it was taken out in 3.11.0.

Why JSON-RPC
------------
Everything else in Transit reaches a box as a file share, and a file share
cannot restart anything. The one thing every Kodi box already listens for is
its own JSON-RPC remote control, so a reboot is one HTTP POST of
System.Reboot to http://<box>:8080/jsonrpc. Nothing to install on either end,
and the standard library can send it -- which matters, because Kodi's Python
has no SSH.

It does need switching on, once per box: Settings - Services - Control -
Allow remote control via HTTP. A box that has not had that done refuses the
connection, and the message says so rather than just "failed".

This is the only module in Transit that talks to the network itself. It is
kept apart from transfer.py for that reason: a copy goes through Kodi's
virtual filesystem and nothing else, and it should stay that way.
"""

import base64
import json
import socket
import struct

from compat import (HTTPError, HTTPException, Request, URLError, to_bytes,
                    to_text, urlopen)

# Kodi's own default for its web server, and so for JSON-RPC over HTTP.
DEFAULT_PORT = 8080

# The two ways of having a box load what was sent. Reboot is a JSON-RPC
# method; the reload is a builtin, sent by the EventServer. Held the same way
# so a caller can pass either.
REBOOT = 'System.Reboot'
RELOAD = 'ReloadSkin()'
BUILTINS = (RELOAD,)

# Kodi's EventServer, the UDP remote control kodi-send speaks: its default
# port, and the one packet a builtin needs.
#
# No HELO first, which kodi-send does send. Kodi answers a HELO with its own
# "Detected new connection" toast, and a ReloadSkin() arriving a moment later
# rebuilds that toast while it is on screen, so it came up blank -- no text,
# no icon -- on every reload. The HELO only names the client for that toast;
# the action is taken without it.
DEFAULT_EVENT_PORT = 9777
PT_ACTION = 0x0A
ACTION_EXECBUILTIN = 0x01

# What the box being reloaded is told once its skin is back: a toast of
# Transit's own, with the Transit logo. The image is read on that box, from
# the skin it is running -- skin.paragon ships this file for its home menu --
# since nothing of Transit's is installed over there.
RELOADED_TITLE = 'Paragon Transit'
RELOADED_MESSAGE = 'Skin reloaded'
RELOADED_IMAGE = 'special://skin/media/menu/script.paragon.transit.png'
RELOADED_MILLIS = 5000

# A reboot answers at once, before the box goes down, so a box that says
# nothing for this long is not going to.
TIMEOUT = 5

# Schemes whose authority is a machine on the network. special://home is an
# authority too, and it names this box's own folders, not a box to reboot.
NETWORK_SCHEMES = ('smb', 'nfs', 'sftp', 'ssh', 'ftp', 'ftps', 'http',
                   'https', 'dav', 'davs')


def address_of(host):
    """The network address a box is reached at, or None if it has none.

    Read off the box's own folder: smb://10.0.0.99/Home/addons/ is
    10.0.0.99. A user, password or port in that URL belongs to the share and
    is dropped. A local path or special:// has no box behind it to reboot.
    """
    base = ((host or {}).get('base') or '').strip()
    if '://' not in base:
        return None
    scheme, rest = base.split('://', 1)
    if scheme.lower() not in NETWORK_SCHEMES:
        return None
    authority = rest.split('/', 1)[0]
    authority = authority.rsplit('@', 1)[-1]      # user:password@
    if authority.startswith('['):                 # [ipv6]:port
        address = authority[1:].split(']', 1)[0]
    else:
        address = authority.split(':', 1)[0]
    return address or None


def endpoint(address, port=DEFAULT_PORT):
    """Where a box's JSON-RPC listens."""
    if ':' in address:                            # a bare IPv6 address
        address = '[%s]' % address
    return 'http://%s:%d/jsonrpc' % (address, port)


def _post(url, body, username='', password='', timeout=TIMEOUT):
    """POST `body` as JSON and return the decoded reply. Raises on failure.

    Its own function so the tests can stand in for the network.
    """
    request = Request(url, data=to_bytes(json.dumps(body)))
    request.add_header('Content-Type', 'application/json')
    if username:
        token = base64.b64encode(to_bytes('%s:%s' % (username, password)))
        request.add_header('Authorization', 'Basic %s' % to_text(token))
    handle = urlopen(request, timeout=timeout)
    try:
        return json.loads(to_text(handle.read()))
    finally:
        handle.close()


def reboot(host, port=DEFAULT_PORT, username='', password=''):
    """Ask one box to reboot. (True, '') if it said yes, (False, why) if not."""
    return send(host, REBOOT, port, username, password)


def send(host, method, port=DEFAULT_PORT, username='', password='',
         params=None):
    """Send one JSON-RPC `method` to a box. (True, '') or (False, why).

    For the requests where only "did it take" matters -- reboot, the ping,
    the toast. call() is the same request with Kodi's answer kept.
    """
    ok, _result, why = call(host, method, params, port, username, password)
    return ok, why


def call(host, method, params=None, port=DEFAULT_PORT, username='',
         password=''):
    """Ask a box one JSON-RPC question. (ok, result, why).

    `result` is what Kodi answered, or None when there is none to give. Every
    request to a box goes through here, so they all fail the same way and
    say so the same way. The reasons are written for the person holding the
    remote: which of the things that can be wrong -- no address, remote
    control switched off, the wrong password, the box being off -- this one
    is.
    """
    address = address_of(host)
    if address is None:
        return False, None, 'it has no network address to reach it at'

    body = {'jsonrpc': '2.0', 'method': method, 'id': 1}
    if params:
        body['params'] = params
    try:
        reply = _post(endpoint(address, port), body, username, password)
    except HTTPError as exc:
        if exc.code == 401:
            return False, None, ('it wants a different username or password '
                                 '(Settings - Reload and reboot)')
        return False, None, 'it answered with HTTP %d' % exc.code
    except URLError as exc:
        reason = getattr(exc, 'reason', exc)
        if isinstance(reason, socket.timeout):
            return False, None, 'it did not answer - is it switched on?'
        return False, None, ('it would not connect - turn on "Allow remote '
                             'control via HTTP" on it, or check it is '
                             'switched on')
    except socket.timeout:
        return False, None, 'it did not answer - is it switched on?'
    except (HTTPException, socket.error):
        # Connected, asked, and then hung up before the reply was finished,
        # which is what a box going down does. The request reached it, and
        # that is as far as anyone can tell from here. A refused or
        # unreachable box never gets this far: urlopen reports those as the
        # URLError above.
        return True, None, ''
    except ValueError:
        return False, None, 'it gave an answer Transit did not understand'
    # "OK" from Reboot, "pong" from Ping, a dict from a question: any result
    # is a yes.
    if isinstance(reply, dict) and 'result' in reply and not reply.get('error'):
        return True, reply['result'], ''
    error = reply.get('error') if isinstance(reply, dict) else None
    if isinstance(error, dict) and error.get('message'):
        return False, None, 'it refused: %s' % error['message']
    return False, None, 'it gave an answer Transit did not understand'


# ---------------------------------------------------------------------------
# Reloading the skin, which JSON-RPC cannot do
# ---------------------------------------------------------------------------

def _packet(kind, payload=b'', token=0x5452414E):
    """One EventServer packet: a 32-byte header, then the payload.

    The header is "XBMC", protocol 2.0, the packet type, sequence 1 of 1,
    the payload length, a client token and ten reserved bytes -- the layout
    kodi-send's xbmcclient.py writes. The token is any fixed number; this
    one spells TRAN.
    """
    header = b'XBMC' + struct.pack('!BBHIIHI10x', 2, 0, kind, 1, 1,
                                   len(payload), token)
    return header + payload


def _builtin_packets(builtin):
    """The packets that run `builtin`: one ACTION, and no HELO (see above)."""
    action = struct.pack('!B', ACTION_EXECBUILTIN) + to_bytes(builtin) + b'\0'
    return [_packet(PT_ACTION, action)]


def _send_event(address, port, builtin):
    """Send one builtin to a box's EventServer. Raises socket.error if it
    cannot even leave this machine. Its own function so tests can stand in."""
    family, kind, proto, _name, where = socket.getaddrinfo(
        address, port, 0, socket.SOCK_DGRAM)[0]
    sock = socket.socket(family, kind, proto)
    try:
        for packet in _builtin_packets(builtin):
            sock.sendto(packet, where)
    finally:
        sock.close()


def reload_skin(host, port=DEFAULT_PORT, username='', password='',
                event_port=None):
    """Ask one box to reload its skin, as F5 does. (True, '') or (False, why)."""
    return run_builtin(host, RELOAD, port, username, password, event_port)


def run_builtin(host, builtin, port=DEFAULT_PORT, username='', password='',
                event_port=None):
    """Run one Kodi builtin on a box. (True, '') or (False, why).

    JSON-RPC has no way to run a builtin, so this goes by the EventServer:
    UDP, the channel kodi-send uses. That needs its
    own switch on the box -- Allow remote control from applications on other
    systems -- and it never answers, so on its own a box that is off would
    read as success.

    So the box is pinged over JSON-RPC first, on the same port and password
    as rebooting. That catches the box being off, remote control being off
    and the wrong password, with the same reasons rebooting gives. What it
    cannot catch is the EventServer switch alone being off, which is why the
    README and the settings name it.
    """
    ok, why = send(host, 'JSONRPC.Ping', port, username, password)
    if not ok:
        return ok, why
    try:
        _send_event(address_of(host), event_port or DEFAULT_EVENT_PORT,
                    builtin)
    except (socket.error, socket.gaierror) as exc:
        return False, 'it could not be sent: %s' % exc
    return True, ''


def announce_reload(host, port=DEFAULT_PORT, username='', password=''):
    """Put Transit's own "Skin reloaded" toast up on a box. (ok, why).

    Sent after the reload has had time to finish rather than with it: a
    toast already on screen when ReloadSkin() lands is rebuilt with nothing
    in it, which is the blank toast this replaces.
    """
    return send(host, 'GUI.ShowNotification', port, username, password,
                params={'title': RELOADED_TITLE, 'message': RELOADED_MESSAGE,
                        'image': RELOADED_IMAGE,
                        'displaytime': RELOADED_MILLIS})
