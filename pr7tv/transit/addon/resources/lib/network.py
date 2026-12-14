# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

Watching the network itself: the router, the internet, name lookups, other
devices such as the NAS, and the Kodi boxes -- so that when things drop,
there is a record of which link it was.

Testing the chain from the inside out
-------------------------------------
Everything a box asks for has to get through the same links in order, and
the first one that fails says where the trouble is:

  1. this box's own connection   -- no address at all: its cable or Wi-Fi
  2. the router                  -- the local network: router, switch, Wi-Fi
  3. the internet, by address    -- router fine, internet not: ISP or modem
  4. name lookups (DNS)          -- internet fine, names not: DNS
  5. each other device and box   -- that one device

So a failure only counts at the first link that failed. With the router
down, the internet, the NAS and every box fail too, and saying so eight
times would hide the one thing that matters. Those are left "unknown" for
the round instead, and only "Router is offline" is said.

A knock, not a ping
-------------------
Each check opens a connection to a port and closes it again. A device that
answers at all -- even to refuse -- is up; silence is down. This rather than
the ping command because it is the same on LibreELEC and Windows, it needs
no reading of ping's output (which Windows translates), and it needs no
privileges. Each target is knocked three times a round, for a reply time and
a loss count: rising times and lost knocks usually come before a drop.

What it cannot see is traffic: which device was using the bandwidth is the
router's to know, not a Kodi add-on's.
"""

import errno
import os
import socket
import sys
import threading
import time

import xbmc

import addon_utils as utils
from compat import to_bytes
import reboot
import status as status_lib

# Knocks per target per round, and how long one may take.
ATTEMPTS = 3
KNOCK_TIMEOUT = 2.0
DNS_TIMEOUT = 5.0

# Ports to knock, most likely to answer first. A router nearly always serves
# its admin page or DNS; a NAS its file share; the two internet addresses are
# Cloudflare's and Google's public DNS, which answer on 443 and 53.
ROUTER_PORTS = (80, 443, 53)
DEVICE_PORTS = (445, 80, 443, 22)
INTERNET = (('1.1.1.1', (443, 53)), ('8.8.8.8', (443, 53)))
DNS_NAMES = ('www.google.com', 'one.one.one.one')

# Asked directly as well as through this machine's own lookups, so a DNS
# failure says whose it was: the router's DNS, or the way out to 1.1.1.1.
PUBLIC_DNS = '1.1.1.1'
DNS_PORT = 53
DNS_QUERY_TIMEOUT = 2.0
_RCODES = {1: 'format error', 2: 'server failure', 4: 'not implemented',
           5: 'refused'}

# Routers whose DNS has answered at least once. Not every router runs DNS,
# and one that never has is not failing when it does not -- only one that
# used to answer and has stopped.
_router_dns_seen = set()

# Slower than this, or any knock lost, is recorded as slow. A router answers
# a box beside it in a few milliseconds; the internet in tens.
SLOW_LOCAL_MS = 100
SLOW_INTERNET_MS = 300

# Other devices to watch, set in Settings - Network as device1 to device3.
DEVICE_SLOTS = 3

# A drop shorter than this is "a brief drop" in the history: one missed round.
BRIEF_SECONDS = 120

DEFAULT_ROUTER = '10.0.0.1'
DEFAULT_KEEP_DAYS = 14

_REFUSED = set([errno.ECONNREFUSED, 10061])        # 10061: Windows' refused
_UNREACHABLE = set([getattr(errno, 'EHOSTUNREACH', 113),
                    getattr(errno, 'ENETUNREACH', 101), 10065, 10051])

# The port each address last answered on, so later rounds knock that one
# rather than waiting out the ones it never answers.
_answered_on = {}

# A lookup that failed, kept apart from how long one took. It used to be
# False, and 0.0 == False in Python: a cached name answered within one tick
# of Windows' clock measured 0 ms and was taken for a failure, so "DNS is
# offline" came every round on a network that was fine.
_FAILED = object()

# The finest clock this Python has for timing a reply. time.time() steps in
# about 15 ms on Windows, which a router beside the box answers well inside.
# Python 2 has no perf_counter; its time.clock is fine on Windows, but on
# Linux it counts processor time, not time passing, so time.time() there.
if hasattr(time, 'perf_counter'):
    _TICK = time.perf_counter
elif sys.platform.startswith('win'):  # pragma: no cover - Kodi 17 on Windows
    _TICK = time.clock
else:  # pragma: no cover - Kodi 17 on LibreELEC
    _TICK = time.time


def _clock():
    """Seconds, as finely as this machine can tell, for timing a reply."""
    return _TICK()


# ---------------------------------------------------------------------------
# Knocking
# ---------------------------------------------------------------------------

def _connect(address, port, timeout):
    """Open a connection and close it. Its own function so tests stand in."""
    connection = socket.create_connection((address, port), timeout)
    connection.close()


def knock(address, port, timeout=KNOCK_TIMEOUT):
    """(answered, milliseconds, why) for one knock on one port."""
    started = _clock()
    try:
        _connect(address, port, timeout)
        return True, (_clock() - started) * 1000.0, ''
    except socket.timeout:
        return False, None, 'did not answer'
    except (socket.error, OSError) as exc:
        code = getattr(exc, 'errno', None)
        if code is None and getattr(exc, 'args', None):
            code = exc.args[0]
        if code in _REFUSED:
            # Turned away, which only something that is there can do.
            return True, (_clock() - started) * 1000.0, ''
        if code in _UNREACHABLE:
            return False, None, 'unreachable'
        return False, None, '%s' % exc


class Probe(object):
    """One target's round: up or not, how fast, how much was lost."""

    def __init__(self, name, address=''):
        self.name = name
        self.address = address
        self.up = False
        self.ms = None          # average reply time of the knocks answered
        self.lost = 0           # knocks of ATTEMPTS that got no answer
        self.attempts = ATTEMPTS
        self.why = ''

    def slow(self, limit):
        """Up, but slow or losing knocks: worth a line in the history."""
        return self.up and (self.lost > 0 or
                            (self.ms is not None and self.ms > limit))

    def quality(self):
        """"3 ms", "450 ms, 1 of 3 lost", or why it is down."""
        if not self.up:
            return self.why or 'no answer'
        text = '%d ms' % round(self.ms) if self.ms is not None else 'answered'
        if self.lost:
            text += ', %d of %d lost' % (self.lost, self.attempts)
        return text


def probe(name, address, ports, timeout=KNOCK_TIMEOUT):
    """Knock on `address` ATTEMPTS times. A Probe.

    The first knock tries each port until one answers; the rest use only the
    port that answered, or the likeliest one if none did. So a device that is
    off costs one search of its ports, not three, and a round stays short.
    """
    found = Probe(name, address)
    remembered = _answered_on.get(address)
    order = ([remembered] if remembered in ports else []) + \
        [port for port in ports if port != remembered]
    times = []
    for attempt in range(ATTEMPTS):
        tried = order if attempt == 0 else order[:1]
        for port in tried:
            answered, ms, why = knock(address, port, timeout)
            if answered:
                times.append(ms)
                _answered_on[address] = port
                order = [port] + [p for p in order if p != port]
                break
            found.why = why
    found.lost = ATTEMPTS - len(times)
    found.up = bool(times)
    if times:
        found.ms = sum(times) / len(times)
        found.why = ''
    return found


def _resolve(name):
    """Look a name up. Its own function so tests stand in."""
    socket.getaddrinfo(name, 443)


def _dns_query(server, name, timeout):
    """Ask `server` one DNS question for `name`. Its reply code; raises if
    there is no reply. Its own function so tests stand in.

    The question is the standard 12-byte header and one A-record query, on
    UDP port 53, as any resolver sends it.
    """
    import random
    import struct
    ident = random.randint(0, 0xffff)
    question = b''.join(struct.pack('!B', len(part)) + to_bytes(part)
                        for part in name.split('.') if part) + b'\0'
    packet = (struct.pack('!HHHHHH', ident, 0x0100, 1, 0, 0, 0) + question +
              struct.pack('!HH', 1, 1))
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(packet, (server, DNS_PORT))
        while True:
            data, _sender = sock.recvfrom(1500)
            if len(data) < 12:
                continue
            reply, flags = struct.unpack('!HH', data[:4])
            if reply == ident and flags & 0x8000:
                return flags & 0x000f
    finally:
        sock.close()


def ask_server(server, name=DNS_NAMES[0], timeout=DNS_QUERY_TIMEOUT):
    """(answered, milliseconds, why) for one DNS question to one server.

    "No such name" is an answer -- the server is working. "Server failure"
    is not: it answered, but cannot look anything up.
    """
    started = _clock()
    try:
        code = _dns_query(server, name, timeout)
    except socket.timeout:
        return False, None, 'did not answer'
    except (socket.error, OSError) as exc:
        return False, None, '%s' % exc
    if code in (0, 3):
        return True, (_clock() - started) * 1000.0, ''
    return False, None, 'answered %s' % _RCODES.get(code, 'error %d' % code)


def probe_dns(names=DNS_NAMES, timeout=DNS_TIMEOUT, router=None):
    """Can names be looked up, and if not, whose DNS has failed?

    Three questions at once: this machine's own lookups of `names` (what
    every program here gets), and one question each straight to the router's
    DNS and to 1.1.1.1. DNS is up when this machine's lookups work and the
    router's DNS -- once it has been seen to answer -- still does. When it
    is down, `why` says which of the three failed.

    In threads with a deadline, since a lookup has no timeout of its own and
    a failing one can hang for many seconds.
    """
    found = Probe('DNS')
    found.attempts = len(names)
    answers = [None] * len(names)
    errors = [''] * len(names)
    servers = {}

    def one(index, name):
        started = _clock()
        try:
            _resolve(name)
            answers[index] = (_clock() - started) * 1000.0
        except Exception as exc:
            answers[index] = _FAILED
            errors[index] = '%s' % exc

    def direct(label, server):
        servers[label] = ask_server(server)

    threads = [threading.Thread(target=one, args=(index, name))
               for index, name in enumerate(names)]
    if router:
        threads.append(threading.Thread(target=direct,
                                        args=('router', router)))
    threads.append(threading.Thread(target=direct,
                                    args=('public', PUBLIC_DNS)))
    for thread in threads:
        thread.daemon = True
        thread.start()
    deadline = time.time() + timeout
    for thread in threads:
        thread.join(max(deadline - time.time(), 0))

    # None is still waiting; _FAILED did not resolve. Anything else is a time,
    # and 0.0 is a time.
    times = [ms for ms in answers if ms is not None and ms is not _FAILED]
    found.lost = len(names) - len(times)
    if times:
        found.ms = sum(times) / len(times)
    own_ok = bool(times)

    router_ok, router_why = (servers.get('router') or (None, None, ''))[::2]
    public_ok = (servers.get('public') or (False,))[0]
    if router and router_ok:
        _router_dns_seen.add(router)
    router_counts = bool(router) and router in _router_dns_seen
    router_failing = router_counts and not router_ok
    found.up = own_ok and not router_failing
    found.servers = {'router': router_ok, 'public': public_ok}

    if found.up:
        return found
    if router_failing and public_ok:
        found.why = "the router's DNS is not answering (%s is)" % PUBLIC_DNS
    elif router_failing:
        found.why = ("no DNS answers - not the router's, not %s" % PUBLIC_DNS)
    elif router_counts and router_ok:
        found.why = ("this machine's lookups fail, though the router's DNS "
                     "answers - %s" % _first_error(errors, answers, timeout))
    elif public_ok:
        found.why = ('names could not be looked up (%s answers) - %s'
                     % (PUBLIC_DNS, _first_error(errors, answers, timeout)))
    else:
        found.why = ('names could not be looked up, and %s does not answer'
                     % PUBLIC_DNS)
    if router_failing and router_why:
        found.why += ' (router: %s)' % router_why
    return found


def _first_error(errors, answers, timeout):
    """Why this machine's own lookups failed: the first error, or a timeout."""
    for error, answer in zip(errors, answers):
        if error:
            return error
        if answer is None:
            return 'no answer within %d s' % timeout
    return 'no answer'


def best(name, probes):
    """One Probe from several that test the same thing: up if any is."""
    up = [one for one in probes if one.up]
    if not up:
        found = Probe(name)
        found.lost = ATTEMPTS
        found.why = probes[0].why if probes else 'no answer'
        return found
    return min(up, key=lambda one: (one.lost, one.ms))


# ---------------------------------------------------------------------------
# One measurement of everything
# ---------------------------------------------------------------------------

def devices():
    """The other devices to watch, from Settings - Network: [(name, address)]."""
    found = []
    for slot in range(1, DEVICE_SLOTS + 1):
        address = utils.get_setting('device%d_address' % slot, '').strip()
        if address:
            name = utils.get_setting('device%d_name' % slot, '').strip()
            found.append((name or address, address))
    return found


def own_address():
    """This machine's address, or '' when it has none to speak of."""
    try:
        address = xbmc.getIPAddress() or ''
    except Exception:
        address = ''
    return '' if address in ('', '0.0.0.0', '127.0.0.1') else address


class Snapshot(object):
    """Everything one round found."""

    def __init__(self):
        self.own = ''
        self.router = None
        self.internet = None
        self.dns = None
        self.devices = []        # Probe each
        self.boxes = []          # (host, up, why) each


def measure(hosts):
    """Knock, look up and ping everything at once. A Snapshot."""
    shot = Snapshot()
    shot.own = own_address()
    router = utils.get_setting('router_address', DEFAULT_ROUTER).strip()
    named = devices()
    boxes = [host for host in status_lib.others(hosts)
             if reboot.address_of(host) is not None]
    rpc = (utils.get_int('rpc_port', reboot.DEFAULT_PORT),
           utils.get_setting('rpc_user', 'kodi'),
           utils.get_setting('rpc_password', ''))

    jobs = []
    if router:
        jobs.append(('router', lambda: probe('Router', router, ROUTER_PORTS)))
    for address, ports in INTERNET:
        jobs.append(('internet', lambda a=address, p=ports:
                     probe('Internet', a, p)))
    jobs.append(('dns', lambda: probe_dns(router=router or None)))
    for name, address in named:
        jobs.append(('device', lambda n=name, a=address:
                     probe(n, a, DEVICE_PORTS)))
    for host in boxes:
        jobs.append(('box', lambda h=host: (h,) + reboot.send(
            h, 'JSONRPC.Ping', *rpc)))

    def failed(job, exc):
        return None

    results = status_lib.in_parallel(lambda job: job[1](), jobs, failed)
    internet = []
    for (kind, _job), result in zip(jobs, results):
        if result is None:
            continue
        if kind == 'router':
            shot.router = result
        elif kind == 'internet':
            internet.append(result)
        elif kind == 'dns':
            shot.dns = result
        elif kind == 'device':
            shot.devices.append(result)
        else:
            shot.boxes.append(result)
    shot.internet = best('Internet', internet)
    return shot


# ---------------------------------------------------------------------------
# What it means
# ---------------------------------------------------------------------------

class Condition(object):
    """One thing that is up, down, or not knowable this round.

    `up` is None when an earlier link failed, which says nothing either way
    about this one.
    """

    def __init__(self, key, name, kind, up, detail='', why=''):
        self.key = key
        self.name = name
        self.kind = kind
        self.up = up
        self.detail = detail
        self.why = why


# What each kind of outage means, for the history: (what happened, where).
MEANING = {
    'this-box': ('This box lost its network', 'its own cable or Wi-Fi'),
    'router': ('Router unreachable', 'the local network: router, switch, '
               'cable or Wi-Fi'),
    'internet': ('Internet down, router OK', 'the ISP or the modem'),
    'dns': ('Name lookups failing, internet OK', 'DNS'),
    'device': ('%s offline', 'that device'),
    'box': ('%s offline', 'that box'),
    'slow': ('%s slow', ''),
}


def diagnose(shot):
    """The conditions this round, the first failed link and the rest unknown.

    Slow links are their own conditions, of kind "slow": recorded, never
    alerted on.
    """
    conditions = []
    own_ok = bool(shot.own)
    conditions.append(Condition('this-box', "This box's network", 'this-box',
                                own_ok,
                                why='' if own_ok else 'no network address'))

    router_ok = None
    if own_ok and shot.router is not None:
        router_ok = shot.router.up
    if shot.router is not None:
        conditions.append(Condition(
            'router', 'Router', 'router', router_ok,
            shot.router.quality(), shot.router.why))

    local_ok = own_ok and router_ok is not False
    internet_ok = shot.internet.up if local_ok else None
    conditions.append(Condition('internet', 'Internet', 'internet',
                                internet_ok, shot.internet.quality(),
                                shot.internet.why))
    dns_ok = shot.dns.up if internet_ok else None
    conditions.append(Condition('dns', 'DNS', 'dns', dns_ok,
                                shot.dns.quality(), shot.dns.why))

    for device in shot.devices:
        conditions.append(Condition(
            'device:%s' % device.address, device.name, 'device',
            device.up if local_ok else None, device.quality(), device.why))
    for host, up, why in shot.boxes:
        conditions.append(Condition(
            'box:%s' % host.get('id'), host.get('name') or host.get('id'),
            'box', up if local_ok else None, 'online' if up else why, why))

    def slow(key, found, limit, known):
        if found is not None and known:
            conditions.append(Condition(
                'slow:%s' % key, found.name, 'slow',
                not found.slow(limit), found.quality()))

    slow('router', shot.router, SLOW_LOCAL_MS, router_ok)
    slow('internet', shot.internet, SLOW_INTERNET_MS, internet_ok)
    for device in shot.devices:
        slow(device.address, device, SLOW_LOCAL_MS, local_ok and device.up)
    return conditions


def now_lines(shot, conditions):
    """The Network screen: one line per link, inside out, as things are now.

    A link behind one that failed reads "not checked" rather than "down", so
    a router outage does not send anyone looking at the NAS.
    """
    lines = ['This box: %s' % (shot.own or 'no network address')]
    by_key = dict((condition.key, condition) for condition in conditions)

    def state(condition, found, blocked_by):
        if condition is None or condition.up is None:
            return 'not checked - %s' % blocked_by
        if condition.up:
            return 'OK - %s' % found.quality() if found else 'online'
        return 'down - %s' % (found.why if found else condition.why)

    blocked = ('this box has no network' if not shot.own
               else 'the router is down')
    if shot.router is not None:
        lines.append('Router %s: %s' % (shot.router.address, state(
            by_key.get('router'), shot.router, blocked)))
    lines.append('Internet: %s' % state(by_key.get('internet'),
                                        shot.internet, blocked))
    lines.append('DNS: %s' % state(
        by_key.get('dns'), shot.dns,
        blocked if by_key.get('internet') is None
        or by_key['internet'].up is None else 'the internet is down'))
    for device in shot.devices:
        lines.append('%s %s: %s' % (device.name, device.address, state(
            by_key.get('device:%s' % device.address), device, blocked)))
    for host, up, why in shot.boxes:
        condition = by_key.get('box:%s' % host.get('id'))
        if condition is None or condition.up is None:
            text = 'not checked - %s' % blocked
        else:
            text = 'online' if up else 'offline - %s' % why
        lines.append('%s: %s' % (host.get('name') or host.get('id'), text))
    return lines


# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------

def folder():
    return os.path.join(utils.PROFILE_PATH, 'network')


class History(object):
    """Outages, start to end, kept on disk; and a log line per check a day.

    An outage is opened at the first failed round and closed at the first
    good one. A single missed round is kept too, labelled a brief drop: for
    a network that keeps dropping, the short ones are the clue.
    """

    EVENTS = 'history.json'

    def __init__(self, where=None, days=DEFAULT_KEEP_DAYS):
        self.where = where or folder()
        self.days = days
        self.events = self._load()

    def _path(self, name):
        return os.path.join(self.where, name)

    def _load(self):
        try:
            handle = open(self._path(self.EVENTS), 'r')
            try:
                import json
                found = json.loads(handle.read())
            finally:
                handle.close()
        except (IOError, OSError, ValueError):
            return []
        return [event for event in found if isinstance(event, dict)] \
            if isinstance(found, list) else []

    def _save(self):
        import json
        try:
            if not os.path.isdir(self.where):
                os.makedirs(self.where)
            temporary = self._path(self.EVENTS + '.new')
            handle = open(temporary, 'w')
            try:
                handle.write(json.dumps(self.events, indent=1, sort_keys=True))
            finally:
                handle.close()
            if os.path.exists(self._path(self.EVENTS)):
                os.remove(self._path(self.EVENTS))
            os.rename(temporary, self._path(self.EVENTS))
        except (IOError, OSError) as exc:
            utils.log('Could not save the network history: %s' % exc,
                      xbmc.LOGERROR)

    def open_event(self, key):
        for event in self.events:
            if event.get('key') == key and event.get('end') is None:
                return event
        return None

    def update(self, now, conditions):
        """Open and close outages from one round. True if anything changed."""
        changed = False
        for condition in conditions:
            if condition.up is None:
                continue
            event = self.open_event(condition.key)
            if condition.up is False and event is None:
                self.events.append({
                    'key': condition.key, 'name': condition.name,
                    'kind': condition.kind, 'start': now, 'end': None,
                    'detail': condition.detail})
                changed = True
            elif condition.up is False and condition.kind == 'slow':
                event['detail'] = condition.detail      # the latest reading
            elif condition.up and event is not None:
                event['end'] = now
                changed = True
        cutoff = now - self.days * 86400
        kept = [event for event in self.events
                if event.get('end') is None or event['end'] >= cutoff]
        if len(kept) != len(self.events):
            self.events = kept
            changed = True
        if changed:
            self._save()
        return changed

    def log(self, now, shot):
        """One line per target to today's CSV, and old days cleared away.

        A plain CSV a spreadsheet opens, for whoever has to be shown that
        the drops were on their side.
        """
        rows = []
        stamp = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now))

        def row(target, address, up, ms, lost, why):
            rows.append('%s,%s,%s,%s,%s,%s,%s\n' % (
                stamp, target.replace(',', ' '), address,
                'up' if up else 'down',
                '' if ms is None else '%d' % round(ms),
                '' if lost is None else lost, (why or '').replace(',', ';')))

        row('This box', shot.own, bool(shot.own), None, None,
            '' if shot.own else 'no network address')
        for found in [shot.router, shot.internet, shot.dns] + shot.devices:
            if found is not None:
                row(found.name, found.address, found.up, found.ms, found.lost,
                    found.why)
        for host, up, why in shot.boxes:
            row(host.get('name') or host.get('id'),
                reboot.address_of(host) or '', up, None, None, why)

        name = time.strftime('network-%Y-%m-%d.csv', time.localtime(now))
        try:
            if not os.path.isdir(self.where):
                os.makedirs(self.where)
            path = self._path(name)
            fresh = not os.path.exists(path)
            handle = open(path, 'a')
            try:
                if fresh:
                    handle.write('time,target,address,state,ms,lost,why\n')
                handle.write(''.join(rows))
            finally:
                handle.close()
            self._clear_old_logs(now)
        except (IOError, OSError) as exc:
            utils.log('Could not write the network log: %s' % exc,
                      xbmc.LOGERROR)

    def _clear_old_logs(self, now):
        oldest = time.strftime('network-%Y-%m-%d.csv',
                               time.localtime(now - self.days * 86400))
        for name in os.listdir(self.where):
            if name.startswith('network-') and name.endswith('.csv') \
                    and name < oldest:
                try:
                    os.remove(self._path(name))
                except OSError:
                    pass

    def newest_first(self):
        return sorted(self.events, key=lambda event: event.get('start', 0),
                      reverse=True)


def _when(stamp, now):
    """"07:12", "Yesterday 07:12", "Mon 3 Oct 07:12" -- day only if not today."""
    then, today = time.localtime(stamp), time.localtime(now)
    clock = time.strftime('%H:%M', then)
    if then[:3] == today[:3]:
        return 'Today %s' % clock
    if then[:3] == time.localtime(now - 86400)[:3]:
        return 'Yesterday %s' % clock
    return '%s %s' % (time.strftime('%a %d %b', then), clock)


def describe_event(event, now):
    """One history line: when, what, how long, and where to look."""
    kind = event.get('kind')
    what, where = MEANING.get(kind, ('%s', ''))
    if '%s' in what:
        what = what % event.get('name', '')
    if kind == 'dns' and event.get('detail'):
        # Which DNS failed is the whole point of the line.
        where = event['detail']
    if kind == 'slow' and event.get('detail'):
        what = '%s: %s' % (what, event['detail'])
    start, end = event.get('start', now), event.get('end')
    if end is None:
        when = '%s - now' % _when(start, now)
        length = 'ongoing, %s so far' % _minutes(now - start)
    else:
        when = '%s - %s' % (_when(start, now),
                            time.strftime('%H:%M', time.localtime(end)))
        length = ('brief drop' if end - start < BRIEF_SECONDS
                  else _minutes(end - start))
    line = '%s  %s - %s' % (when, what, length)
    return '%s - %s' % (line, where) if where else line


def _minutes(seconds):
    import alerts
    return alerts.minutes(seconds)


# ---------------------------------------------------------------------------
# One round, as the service runs it
# ---------------------------------------------------------------------------

def check_round(watch, history, hosts, now, notify, alerting=True,
                recording=True):
    """Measure, diagnose, alert and record. The messages shown.

    `watch` is the same alerts.Watch the box alerts always used, so every
    outage -- router, internet, NAS or box -- is said the same way and on
    the same schedule. Slow links are recorded and not alerted on.
    """
    shot = measure(hosts)
    conditions = diagnose(shot)
    shown = []
    if alerting:
        for condition in conditions:
            if condition.up is None or condition.kind == 'slow':
                continue
            grace = 0
            if condition.kind == 'box':
                grace = utils.rebooting_until(condition.key.split(':', 1)[1])
            message = watch.observe(condition.key, condition.name,
                                    condition.up, condition.why, now, grace)
            if message:
                notify(message)
                shown.append(message)
                utils.log('Alert: %s%s' % (
                    message, '' if condition.up else ' (%s)' % condition.why))
        watch.forget_all_but(set(condition.key for condition in conditions
                                 if condition.kind != 'slow'))
    if recording:
        history.update(now, conditions)
        history.log(now, shot)
    return shown
