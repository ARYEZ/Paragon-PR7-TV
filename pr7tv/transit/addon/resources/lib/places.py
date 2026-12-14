# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

The directory speed dial.

The third speed dial in Paragon, after Paragon TV's channels and palette.py's
colours, and it works the way the other two do: a short numbered list, the
number jumps straight there, and the list lives as plain JSON in the profile
so it can be hand-edited and copied between boxes.

What it is for is moving folders between Kodi boxes -- pushing a new
skin.paragon to the three boxes in the house rather than scp-ing it three
times. So the slots are paired by number across hosts: slot 1 here and slot 1
on the office box are the two ends of one copy, which is what makes "sync 1"
and "sync 1 everywhere" possible at all.

A host is a base, a slot is a path relative to it
-------------------------------------------------
A slot does not hold a whole path. It holds a `rel` -- a relative path -- and
the host it belongs to holds the `base` that rel hangs off. The full path is
only ever assembled by join(), from a base this add-on holds and a rel that
has been through clean_rel().

That split is doing three jobs:

  * It is the same guard remote.py documents for its static routes. A rel is
    checked for "..", for a leading slash and for a drive letter, and the
    path is then *rebuilt* rather than sanitised in place. A slot that could
    hold "../../../storage/.kodi/userdata" would make a folder copy able to
    reach anywhere on the box, and one of these copies overwrites its
    destination.
  * It makes pairing fall out for free. Slot 1 is usually the same rel on
    every host -- "skin.paragon" under one base here and another there -- so
    copying a slot to every box is copying one rel, not editing four paths.
  * It keeps credentials in one place. If a base ever needs a user and
    password in its URL, they sit on the host and not smeared across slots.

Empty rel is legal and means the base itself. An unconfigured slot is None,
which is a different thing and is why the two are not both spelled "".

A slot may keep a base of its own
---------------------------------
One base per box is right until a slot needs something the base cannot reach.
The logs are that case: temp sits beside addons rather than under it, so a
slot pointed at kodi.log's folder has nothing to hang off, and clean_rel
refuses the ".." that would climb out.

So a slot may carry a `base` of its own, and then it hangs off that instead of
the host's. It is stored on the slot rather than as a second host, so nothing
about the pairing changes -- slot 4 here still copies to slot 4 there,
wherever either of them points -- and changing where the box points leaves an
overridden slot where it is, which is the whole reason to override one.
"""

# Five. Four is a row of buttons you can hit without looking, which is where
# Paragon TV's speed dial stops and where this one stopped; the fifth is a
# scroll away, and exists because the two folders worth having on every box --
# the log and userdata -- are both fixed, and taking one of the four free
# slots for userdata would cost a box a favourite.
SLOT_COUNT = 5

# Slot 4 is the log slot. It is the one pointed at temp on every box,
# and the reason it is a slot at all is fetching kodi.log off a box that is
# misbehaving, which is why it only ever copies towards this box.
#
# Kodi holds its own kodi.log open for as long as it runs. On Windows that
# means a copy the other way cannot overwrite it at all -- the file is locked
# and the copy fails partway -- and on a box where it can, it would put this
# box's log where that box's own log belongs, which is the one file anybody
# looking in that folder wants to be the box's own.
LOG_SLOT = 3

# And slot 5 starts at userdata, which is the other folder every box keeps in
# the same place: the databases, guisettings.xml, the keymaps, the favourites
# and every add-on's own data underneath.
USERDATA_SLOT = 4

# The log slot points at the same folder on every box and is not asked about.
# These are all LibreELEC, whose [Home] share is /storage/.kodi, which puts
# Kodi's temp -- where kodi.log is written -- at Home/temp under the box's
# address. Not under the box's own folder: that is pointed at addons, and
# addons/temp is not where any log has ever been.
#
# {slot index: (what it is called, where it is)}. The name is the big line on
# screen and says what the folder is for; the small line is the folder's own
# name, which is "temp".
FIXED_FOLDERS = {
    LOG_SLOT: ('Kodi log', 'Home/temp/'),
}

# Where a slot starts rather than where it stays. Userdata is the right place
# to begin and almost never the right place to stop: what is wanted is usually
# a folder inside it, one add-on's settings or the cache one add-on keeps, and
# those are several levels down and named differently on every box.
DEFAULT_FOLDERS = {
    USERDATA_SLOT: ('Userdata', 'Home/userdata/'),
}

PLACES_FILE = 'places.json'

# The id the local box always has. Reserved: a host read off disk claiming to
# be "local" is folded into the real one rather than added beside it, so there
# is exactly one "this box" no matter what the file says.
LOCAL_ID = 'local'

# Where a fresh install points the local host. special:// is Kodi's own
# indirection and resolves on any platform, which a hardcoded /storage path
# would not.
DEFAULT_LOCAL_BASE = 'special://home/addons/'


def fetch_only(index):
    """True for a slot that may only be copied towards this box.

    The log slot alone. Userdata is fixed in the same way but copies both
    ways: a box's settings are worth keeping a copy of and worth putting back,
    and unlike kodi.log nothing on this box holds the far end open.
    """
    return index == LOG_SLOT


def default_places():
    """The starter set: this box, pointed at its add-ons, with empty slots."""
    return [{
        'id': LOCAL_ID,
        'name': 'This box',
        'base': DEFAULT_LOCAL_BASE,
        'slots': [None] * SLOT_COUNT,
    }]


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

def clean_rel(rel):
    """A relative path safe to hang off a base, or None if it is not one.

    Returns a forward-slashed path with no leading or trailing slash. The
    empty string is a valid answer and means "the base itself"; None means
    the input could not be made into a relative path at all.

    Refused rather than repaired: anything with a ".." segment, anything
    absolute, and anything with a drive letter. Repairing a traversal by
    stripping the ".." quietly turns a path the user cannot have meant into a
    path that works, and the thing on the other end of this is a recursive
    copy that overwrites what it lands on.
    """
    if rel is None:
        return None
    if not hasattr(rel, 'strip'):
        return None

    # Backslashes first: a Windows-shaped path is a reasonable thing to type
    # and "skin.paragon\\media" should not read as one long segment.
    text = rel.strip().replace('\\', '/')

    # A drive letter makes it absolute on Windows even without a leading
    # slash, so it is checked before the leading-slash test rather than after.
    if len(text) >= 2 and text[1] == ':':
        return None
    if text.startswith('/'):
        return None
    # A scheme means a whole URL was handed in where a relative path belongs.
    if '://' in text:
        return None

    parts = []
    for segment in text.split('/'):
        segment = segment.strip()
        if not segment or segment == '.':
            continue
        if segment == '..':
            return None
        parts.append(segment)
    return '/'.join(parts)


def tail(path):
    """The last segment of a path, without slashes. '' if there is not one.

    Used for the name a slot falls back to, which is the folder's own name --
    "temp" rather than the whole smb:// URL it sits at the end of.
    """
    if path is None or not hasattr(path, 'replace'):
        return ''
    text = path.replace('\\', '/').rstrip('/')
    if not text:
        return ''
    segment = text.rsplit('/', 1)[-1]
    # "smb:" is what is left of a bare scheme, which names nothing.
    return '' if segment.endswith(':') else segment


def clean_base(base):
    """A base directory, trailing-slashed, or None if it is unusable.

    Kodi's VFS wants a trailing slash on a directory and is inconsistent about
    adding one itself, so it is added here once rather than at each call site.
    """
    if base is None or not hasattr(base, 'strip'):
        return None
    text = base.strip().replace('\\', '/')
    if not text:
        return None
    if not text.endswith('/'):
        text += '/'
    return text


def root_of(base):
    """The top of the box a base points into, or None for a local path.

    smb://10.0.0.99/Home/addons/ -> smb://10.0.0.99/, which listdir answers
    with that box's share list. special://home/addons/ -> special://home/,
    which is where temp sits beside addons.

    None for a plain path, because there is no box to walk: this machine's own
    folders are what Kodi's file browser is already good at.
    """
    base = clean_base(base)
    if base is None or '://' not in base:
        return None
    scheme, rest = base.split('://', 1)
    authority = rest.split('/', 1)[0]
    if not scheme or not authority:
        return None
    return '%s://%s/' % (scheme, authority)


def join(base, rel):
    """Assemble the full path for `rel` under `base`, or None.

    Deliberately not os.path.join: on Windows that joins with a backslash,
    which would corrupt an smb:// URL, and these paths are VFS URLs as often
    as they are local paths.
    """
    base = clean_base(base)
    if base is None:
        return None
    rel = clean_rel(rel)
    if rel is None:
        return None
    if not rel:
        return base
    return base + rel + '/'


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def normalise_slot(entry):
    """One slot as it comes off disk, or None if it is empty or unsalvageable.

    None is the ordinary answer for an unconfigured slot, so a file with three
    slots set and one blank loads without complaint.
    """
    if not isinstance(entry, dict):
        return None

    rel = clean_rel(entry.get('rel'))
    if rel is None:
        return None

    # A base of the slot's own is optional, and an unusable one is dropped
    # rather than taken as a reason to throw the slot away: the rel under the
    # host's base is still a slot, and losing the pairing over a bad override
    # would renumber everything after it.
    base = clean_base(entry.get('base'))

    name = entry.get('name')
    if name and hasattr(name, 'strip'):
        name = name.strip()
    else:
        name = ''
    if not name:
        # Fall back to the last segment, which is the folder's own name and
        # is what the user would have typed anyway. An empty rel points at
        # whichever base it hangs off, so the name comes from that instead.
        if rel:
            name = rel.rsplit('/', 1)[-1]
        else:
            name = tail(base) or 'Top level'

    found = {'name': name, 'rel': rel}
    if base:
        # Absent rather than None when there is no override, so a slot that
        # hangs off its host reads on disk exactly as it always has.
        found['base'] = base
    return found


def normalise_slots(raw):
    """Exactly SLOT_COUNT slots, padded and truncated as needed.

    The list is always full length so that slot N is always index N-1 -- the
    pairing is positional, and a short list read off disk would silently
    renumber every slot after the gap.
    """
    entries = list(raw) if isinstance(raw, list) else []
    slots = [normalise_slot(entry) for entry in entries[:SLOT_COUNT]]
    while len(slots) < SLOT_COUNT:
        slots.append(None)
    return slots


def normalise_host(entry):
    """One host as it comes off disk, or None if it cannot be salvaged."""
    if not isinstance(entry, dict):
        return None

    host_id = entry.get('id')
    if not host_id or not hasattr(host_id, 'strip'):
        return None
    host_id = host_id.strip().lower()
    if not host_id:
        return None

    base = clean_base(entry.get('base'))
    if base is None:
        return None

    name = entry.get('name')
    if name and hasattr(name, 'strip'):
        name = name.strip()
    else:
        name = ''

    return {
        'id': host_id,
        'name': name or host_id,
        'base': base,
        'slots': normalise_slots(entry.get('slots')),
    }


def normalise_all(raw):
    """Clean a loaded place list, dropping junk and duplicate ids.

    The local host is guaranteed present and first. Everything else keeps the
    order it was saved in, because that is the order of the host picker.
    """
    hosts = []
    seen = set()
    for entry in (raw if isinstance(raw, list) else []):
        host = normalise_host(entry)
        if host is None or host['id'] in seen:
            continue
        seen.add(host['id'])
        hosts.append(host)

    if LOCAL_ID not in seen:
        hosts.insert(0, default_places()[0])
    else:
        # Keep "this box" at the head of the picker wherever it was saved.
        local = [h for h in hosts if h['id'] == LOCAL_ID]
        hosts = local + [h for h in hosts if h['id'] != LOCAL_ID]
    return hosts


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def find_host(hosts, host_id):
    """Look a host up by id, case-insensitively. None if absent."""
    if not host_id or not hasattr(host_id, 'strip'):
        return None
    wanted = host_id.strip().lower()
    for host in hosts or []:
        if host.get('id') == wanted:
            return host
    return None


def fixed_slot_for(host, index):
    """Slot `index` on `host`, when it is one of the fixed ones. Else None.

    Fixed on every box but this one, because every box but this one is a Kodi
    box reached at an address, and Kodi keeps these two folders in the same
    place on all of them. This box is the far end of both, and where a fetch
    lands is a choice -- for the log it cannot be this box's own temp, which
    Kodi has open.

    A box without an address in its folder is left alone: there is no box root
    to hang Home/temp off, and guessing at one would point the slot somewhere
    nobody named.
    """
    if index not in FIXED_FOLDERS:
        return None
    if not host or host.get('id') == LOCAL_ID:
        return None
    root = root_of(host.get('base'))
    if root is None:
        return None
    name, folder = FIXED_FOLDERS[index]
    return {'name': name, 'rel': '', 'base': root + folder}


def default_slot_for(host, index):
    """Where slot `index` starts on `host`, or None if it has no default.

    Written into the box when it is added and editable from then on, unlike a
    fixed slot, which is computed on every read and cannot be edited at all.
    Also used as the folder the picker opens at when the slot is empty, so
    setting one on a box added before this existed starts in the same place.
    """
    if index not in DEFAULT_FOLDERS:
        return None
    if not host or host.get('id') == LOCAL_ID:
        return None
    root = root_of(host.get('base'))
    if root is None:
        return None
    name, folder = DEFAULT_FOLDERS[index]
    return {'name': name, 'rel': '', 'base': root + folder}


def slot(host, index):
    """Slot `index` (0-based) of `host`, or None if empty or out of range.

    A fixed slot on another box answers with its folder whatever is stored,
    which is what "hardcoded" means here: a slot 4 saved before that rule
    existed pointed at temp under the box's own folder, which resolves to
    addons/temp and holds no log at all.
    """
    if not host:
        return None
    slots = host.get('slots') or []
    if index < 0 or index >= len(slots):
        return None
    fixed = fixed_slot_for(host, index)
    if fixed is not None:
        return fixed
    return slots[index]


def base_for(host, entry):
    """The base a slot hangs off: its own if it has one, its host's if not.

    Every reader of a slot goes through here rather than reaching for
    host['base'], because a slot that has been pointed elsewhere is only
    different in this one respect and nothing else should have to know.
    """
    if isinstance(entry, dict) and entry.get('base'):
        return entry['base']
    return (host or {}).get('base')


def slot_path(host, index):
    """The full path slot `index` points at, or None if it points nowhere."""
    entry = slot(host, index)
    if entry is None:
        return None
    return join(base_for(host, entry), entry.get('rel'))


def set_slot(host, index, rel, name=None, base=None):
    """Point slot `index` at `rel`. Returns True if it took.

    `rel` of None clears the slot, which is how a slot is removed -- the list
    stays SLOT_COUNT long so the numbering never shifts under the pairing.

    `base` is the slot's own base, for a slot that points somewhere the host's
    base cannot reach. Without one the slot hangs off its host, which is the
    ordinary case; it has to be passed again on every write to a slot that has
    one, so that setting a slot is one statement of where it points rather
    than a merge with what was there.
    """
    if not host or index < 0 or index >= SLOT_COUNT:
        return False
    slots = host.setdefault('slots', [None] * SLOT_COUNT)
    while len(slots) < SLOT_COUNT:
        slots.append(None)

    if rel is None:
        slots[index] = None
        return True

    entry = normalise_slot({'rel': rel, 'name': name, 'base': base})
    if entry is None:
        return False
    slots[index] = entry
    return True


# The slots whose destination follows the local box. The ordinary three: the
# log slot points at temp on every box already, and the userdata slot is set
# per box on purpose, because what is wanted inside userdata is one add-on's
# folder and those are named differently everywhere.
FOLLOWING_SLOTS = (0, 1, 2)


def follows_local(index):
    """Whether this slot's destination tracks the local box's."""
    return index in FOLLOWING_SLOTS


def same_place_on(path, from_root, to_root):
    """`path` on one box, as the same place on another. None if it cannot be.

    Only a path under `from_root` can be moved, and only onto a root that
    exists. Everything below the address is kept exactly as it was, because
    the boxes this is for are the same kind of machine with the same layout:
    smb://10.0.0.99/Home/temp/ and smb://10.0.0.55/Home/temp/ are the same
    folder on two of them.
    """
    if not path or not from_root or not to_root:
        return None
    if not path.startswith(from_root):
        return None
    return to_root + path[len(from_root):]


def copy_slot(source, dest, index, clear_when_unset=False):
    """One slot from one box to the same place on another. True when written.

    A slot with a base of its own is translated from the one box's address to
    the other's. One that cannot be -- a local path names a folder on the
    machine it is on and nothing at all on any other -- is left out rather
    than guessed at, because the far end of a slot is what a copy overwrites.

    `clear_when_unset` decides what an unset source slot means. Copying a box
    adds and never clears, because the two boxes are merely alike. A slot that
    follows the local box is a different relationship: there the local slot is
    the only statement of what that slot is for, so when it goes the ones
    following it have nothing left to point at.
    """
    if fixed_slot_for(dest, index) is not None:
        # Fixed on the far end, so copying a model's answer would only write
        # something into places.json that nothing ever reads.
        return False

    entry = slot(source, index)
    if entry is None:
        if clear_when_unset and slot(dest, index) is not None:
            return set_slot(dest, index, None)
        return False

    base = entry.get('base')
    if base:
        base = same_place_on(base, root_of((source or {}).get('base')),
                             root_of((dest or {}).get('base')))
        if base is None:
            return False
    return set_slot(dest, index, entry['rel'], entry['name'], base)


def copy_slots(source, dest):
    """Give `dest` the slots `source` has. Returns how many were set.

    A box is added because it is another Kodi box like the ones already here,
    so its slots are almost always the same folders under a different address.
    Copying them is the difference between setting a box up and setting it up
    four folders at a time with a remote control.

    A slot the source has not set is left alone rather than cleared. Copying
    adds; clearing a slot is its own row, and the numbering is what the
    pairing is made of.
    """
    written = 0
    for index in range(SLOT_COUNT):
        if copy_slot(source, dest, index):
            written += 1
    return written


def follow_local(hosts, local_host, index):
    """Give every other box the local box's slot. (followed, could not).

    The three ordinary slots name one folder, and the boxes this is for are
    the same kind of machine with the same layout, so the far end of slot 1 is
    slot 1's folder under another address. Keeping that true by hand means
    setting the same folder once per box and remembering to; keeping it true
    here means setting it once.

    A box is still free to disagree afterwards. Setting a destination's own
    slot writes only that box and it stays put until the local slot changes
    again, which is the point at which every box is being told the same thing
    anyway.

    Comes back as two numbers because a box that could not follow is worth
    saying out loud: a local slot pinned to a path with no address in it names
    a folder on this machine and nothing at all on any other.
    """
    if not follows_local(index) or not local_host:
        return 0, []

    followed = 0
    stranded = []
    for host in hosts or []:
        if host is local_host or host.get('id') == local_host.get('id'):
            continue
        if copy_slot(local_host, host, index, clear_when_unset=True):
            followed += 1
        elif slot(local_host, index) is not None:
            stranded.append(host.get('name') or host.get('id'))
    return followed, stranded


def pairs(hosts, index, source_id):
    """Every (source, destination) this slot number could copy between.

    The source host paired with each *other* host that has the same slot
    filled in. This is what "sync slot 1 everywhere" is built on, and it is
    also how a single sync is described -- one pair rather than a special
    case.

    A host whose slot `index` is empty is left out rather than guessed at: a
    destination that has not been set is not the same as a destination that
    happens to match the source's rel, and copying into a guess would put
    files somewhere the user never named.
    """
    source = find_host(hosts, source_id)
    if source is None or slot(source, index) is None:
        return []
    found = []
    for host in hosts or []:
        if host.get('id') == source.get('id'):
            continue
        if slot(host, index) is None:
            continue
        found.append((source, host))
    return found
