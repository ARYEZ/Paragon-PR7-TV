# Paragon Transit

Move folders between the Kodi boxes on your network, from a numbered speed
dial. Part of the [Paragon TV project](https://github.com/Aryez).

The job it exists for: pushing a new `skin.paragon` to the three boxes in the
house without copying it to each one by hand.

## How it works

Every box gets **five numbered slots**, four on screen and the fifth a scroll
below them, and the slots are **paired by number**
— slot 1 here and slot 1 on the office box are the two ends of one copy. So
one row sends a slot to one box, another sends it to every box that has that
slot set, and another **gets** it back the other way — a slot number names two
folders, and the copy runs in whichever direction you pick.

```
                  <  OFFICE  >
 1  Paragon Home             1  Paragon Home
    script.paragon.home         script.paragon.home
 2  Paragon TV               2  Paragon TV
    script.paragontv            script.paragontv
 3  Paragon Paradex          3  Paragon Paradex
    script.paragon.paradex      script.paragon.paradex
 4  Logs                     4  Kodi log
    logs                        temp

 press down at the bottom for slot 5
```

Each slot shows two lines: the **name**, which is yours to choose, and the
**folder** it points at underneath. Point a slot at an add-on and it is named
after the add-on — Transit reads the folder's `addon.xml`, here or on another
box, so "Paragon Transit" sits over `script.paragon.transit`, with any `[B]`
or `[COLOR]` formatting taken out. Any other folder is named after itself.
**Rename** changes it from there: "The Skin" over `skin.paragon`. The folder
itself is never renamed, since Kodi finds an add-on by its folder being named
after its id.

The layout and the rules are Paragon TV's speed dial, so the muscle memory
carries over. **Select on the left to send, on the right to get.** An empty
slot offers to be set. **Hold** a slot for the fuller menu of the box whose
column you held — the left is this box, the right is whichever box it is
showing — and hold the box name for setup. The box name is a button — it cycles through your other boxes.

Prefer the plain menus? **Settings → What opens first**, or
`RunScript(script.paragon.transit,action=menu)`.

Fetching is how you get a box's logs onto the machine you actually read them
on: point a slot at `temp` on both ends and **Get from Office**.

### Adding a box

A new box arrives with its slots already filled in, copied from the box added
before it — the same folders under the new address, because these are all the
same kind of machine laid out the same way. A slot pointed outside its base
moves too: `smb://10.0.0.99/Home/temp/` becomes `smb://10.0.0.55/Home/temp/`.
Nothing is asked first, and every slot is one row away from being changed.

This box is the model only when it is the only box there is, since it is as
often as not the Windows machine and laid out its own way. A slot of its own
on a local path is left out rather than guessed at: it names a folder on that
machine and nothing at all on any other.

**Set its slots up like another box...** on a box's menu does the same thing
afterwards, for a box added before the loadout settled.

### Slots 1 to 3 follow this box

Set slot 1, 2 or 3 on this box and every other box gets the same folder under
its own address, so a folder is named once rather than once per box with a
remote control. Clearing one here clears it there too: a slot with nothing
behind it on this box is not one the others should still be claiming.

It only goes outwards. Setting a slot on another box writes that box alone,
and it stays as you set it until this box's slot changes again. A box that
cannot follow — this box's slot points at a path with no address in it, such
as `special://` or a local disk — is named in a notification rather than
skipped quietly.

Slot 4 already points at `temp` on every box, and slot 5 is set per box on
purpose, so neither follows.

### A slot that points somewhere else

A box has one folder and every slot hangs off it, which is what makes a slot
number the unit of a copy rather than four separate paths. `temp` is the
exception that proves it: on most boxes it sits *beside* `addons` rather than
under it, so a slot cannot get to it from a base pointed at the add-ons.

**Somewhere else on this box...** in a slot's setup gives that one slot a
folder of its own. For a box reached by address the first row walks *that
box* — `Browse smb://10.0.0.99/...` — because Kodi's own file browser shows
the machine Kodi is running on, whichever box you meant, and on Windows its
network neighbourhood is usually empty anyway. Nothing else
changes: slot 4 here still copies to slot 4 there, wherever either of them
points, and moving the box itself leaves that slot where it is. **Back
under...** puts it back.

### The fifth slot

Four cards, five slots. **Down** at the bottom of either column moves the view
one slot, so the cards show 2 to 5. Down again, with nothing below left to
show, goes to the box name at the top — the next thing below a column. **Up**
at the top of the left column brings the view back to 1 to 4. The number on
each card is the slot's, so it changes with the view.

Slot 5 **starts** at `Home/userdata` under each box's address, which is where
the databases, `guisettings.xml`, the keymaps and every add-on's own data live.
A starting point and not a rule, unlike slot 4: set it to a folder inside, and
the picker opens in userdata rather than in the box's add-ons. For something
several levels down — one add-on's cache, say — **Somewhere else on...** walks
from userdata first and the box itself second.

It copies **both ways**, so a send overwrites what it lands on, and the
confirmation names the direction and the file count before anything moves.

### Slot 4 only fetches

Slot 4 is the log slot, and on every box but this one it is fixed: `Home/temp`
under that box's address, which is `\\10.0.0.95\Home\temp` in Windows terms.
These are LibreELEC boxes, whose `[Home]` share is `/storage/.kodi`, so that is
where Kodi writes `kodi.log`. It is not asked about and not editable, because
a slot 4 set by hand read as `temp` under the box's *own* folder — which is its
add-ons, so it came to `addons/temp` and held no log at all.

What it is for is getting `kodi.log` off a box that is misbehaving, so it only
ever copies **towards** this box, and selecting it picks **one file** rather
than the folder. That folder is a box's whole temp: caches, fonts, scrapers and
a database beside the two logs. Its menu leads with **Get one file from...**
and keeps **Get the whole folder from...** underneath. Selecting it in either column fetches, no Send
rows appear on its menu, and `action=send,slot=4` is refused.

Kodi holds its own `kodi.log` open for as long as it runs. On Windows a copy
the other way cannot overwrite it at all, and on a box where it can, it would
put this box's log where that box's own log belongs.

This box's end of slot 4 stays yours to choose, and is the one thing about the
slot that needs setting: it is where the logs land, and it must not be this
box's own `temp`. Set it with **Somewhere else on This box...**.

### One file

A slot is the unit of a copy nearly always, but **One file...** walks down into
it and takes a single file — `kodi.log` out of `temp` without the rest of it.
The file keeps its place within the slot, so `temp/kodi.log` arrives as
`temp/kodi.log`, and the folder it lands in is created if nothing else from
that slot has been copied yet.

## A copy overwrites, and never deletes

Files the destination has and the source does not are listed **after** the
copy, and removing them is a separate confirmation. Nothing a sync does is
irreversible; the irreversible part is a decision made against a list you can
read.

The confirmation spells the direction out:

```
Copy skin.paragon
FROM  this box
TO    Office
689 files, 41.2 MB. Files already on Office will be overwritten.
```

Words rather than an arrow, with the destination named twice — an arrow
between two box names is the easiest thing in the world to read backwards, and
reading this one backwards overwrites the wrong box.

## Adding a box

### From Settings

**Settings → Add a box by its address...** asks for two things: what to call
the box (`Bedroom`) and where it is (`10.0.0.35`). It then walks that box, so
its folder is picked from what is really there, and saves it set up like the
boxes already here. A name that is already taken is asked again, with what
you typed still in the keyboard so `Office` becomes `Office 2` with an edit,
and it is settled before the address is asked for. **Add a box...** inside the
add-on asks for its name the same way.

After each box it asks **Add another box?**, listing the boxes so far, so the
whole house can be added in one go. **Done** ends it, and so does backing out
of any step.

The boxes are not kept in Settings. They live in the add-on's own
`places.json` with their slots, and the button adds to that list, so there is
one list of boxes rather than two that could disagree.

### From the add-on

**Boxes and slots → Add a box...** offers three ways, in this order:

- **Enter an address** — type `10.0.0.99` and walk down it, picking the share
  and then the folder from what is really there. A bare address is taken as
  SMB; anything with a scheme (`sftp://root@box`, `nfs://box`) is used as
  given.
- **Browse for it** — Kodi's own file dialog, for a box already set up as a
  source.
- **Type the whole path** — for anything neither reaches, including a path
  that needs credentials in it.

Everything goes through Kodi's virtual filesystem, so SMB, SFTP, NFS and local
paths all behave the same way.

## What is never copied

`.git`, `.svn`, `__pycache__`, `.pyo` and `.pyc`.

`.git` is the one that matters. These add-ons are installed as git clones and
updated with `git pull`, so copying one box's `.git` onto another repoints
that clone at the source's HEAD and refs — and the next pull on the
destination would be against a history it was never on. The folder that keeps
a box updatable is the one folder a copy must not touch.

Skipped files are counted, and the confirmation says so.

## Also refused

- A destination inside its own source, which would grow as it walked and never
  finish.
- A tree deeper than 24 folders. Kodi cannot report a symlink, so a loop is
  otherwise indistinguishable from a very deep tree.
- A tree over 20,000 files, so a slot pointed at the root by accident stops.
- A slot path containing `..`. A slot holds a path *relative* to its box's
  base and the full path is only ever rebuilt from the two, because the thing
  on the other end is a recursive copy that overwrites what it lands on.

## RunScript

For a keymap or a favourite:

```
RunScript(script.paragon.transit)
RunScript(script.paragon.transit,action=send,slot=1,to=office)
RunScript(script.paragon.transit,action=send,slot=1,to=all)
RunScript(script.paragon.transit,action=get,slot=3,from=office)
RunScript(script.paragon.transit,action=add)
RunScript(script.paragon.transit,action=status)
RunScript(script.paragon.transit,action=network)
```

`action=add` is the Settings button: name, address, the walk, then "Add
another box?".

There is no `from=all`. Three boxes copied into one folder would overwrite each
other and the winner would be whichever finished last.

`to=` takes a box's id, which is its name lowercased with the spaces and
punctuation removed. A send started this way still shows its confirmation: the
point of a shortcut is skipping the menus, not skipping the question about
overwriting a box.

## Reloading the skin, or rebooting, on the boxes a copy went to

A new skin or add-on is copied as files, and a box only uses it once Kodi
loads it again. So after a **send** that copied anything, Transit asks —
after the question about files only on Office, so this is the last thing that
happens:

```
Office has the new files
  Reload the skin on Office  (instant)
  Reboot Office  (about a minute)
  Not now
```

**Reload the skin** is what F5 does, and it is all a skin change needs, so it
is first. **Reboot** is for an add-on, whose Python Kodi keeps loaded, and for
anything else. Back is **Not now**. **Send to all** asks once, after the last
copy, naming every box that got something. Each box's own menu has **Reload
the skin on …** and **Reboot …** rows too; the reload does not ask first,
since it stops nothing that is playing.

Only boxes reached at an address are offered. Fetching onto this box is never
followed by either, and this box is never reloaded or rebooted.

Reboot uses Kodi's own JSON-RPC remote control (`System.Reboot`, sent to
`http://<box>:8080/jsonrpc`), so **each box needs Settings → Services →
Control → Allow remote control via HTTP** switched on.

F5 is the builtin `ReloadSkin()`, and JSON-RPC cannot run a builtin, so the
reload goes by Kodi's **EventServer** instead: UDP on port 9777, what
`kodi-send` uses. That needs **Allow remote control from applications on other
systems** switched on as well, just below the first. The EventServer never
answers, so Transit pings the box over JSON-RPC first: a box that is off, or
has remote control off, or wants another password, says so. If the ping
passes and the skin still does not reload, it is that second switch.

A few seconds after the reload, the box shows a **Paragon Transit — Skin
reloaded** notification with the Transit logo. It is sent once the skin is
back rather than with the reload, since a notification on screen when the
skin reloads is rebuilt empty. The logo is read from the skin on that box
(`media/menu/script.paragon.transit.png`, which skin.paragon has), so nothing
of Transit's needs to be installed there.

**Settings → Reload and reboot** holds the port, username and password (8080,
`kodi`, none by default), and can turn the question off. A box that does not
respond says why: remote control switched off, the wrong password, or the box
being off.

(3.9.0 to 3.10.3 also offered **Restart Kodi**. A reload covers a skin and a
reboot covers the rest, so it was taken out in 3.11.0.)

## Box status

How every other box is doing, at a glance:

```
Box status
  Office   -  Online - Playing The Office S02E05 Halloween
  Kitchen  -  Online - Idle
  Bedroom  -  Offline - it did not answer - is it switched on?
  Check again
```

Pick a box for the rest: its Kodi version, what it is playing, free space,
uptime, free memory and CPU temperature, with **Reload the skin** and
**Reboot** right there. The values are the ones Kodi's own System Info screen
shows, as the box gives them.

It is asked over the same remote control rebooting uses, so nothing is
installed on the boxes — only **Allow remote control via HTTP**. The boxes are
asked all at once, so a box that is off costs one five-second wait rather than
five seconds each. The list is asked again every time it is shown.

It is on the plain menu, at the top of **Boxes and slots** (which the speed
dial opens when the box name is held), as **Settings → Box status**, and as
`RunScript(script.paragon.transit,action=status)`.

## Alerts when a box goes offline

Transit watches the other boxes in the background and says so when one goes
down — and goes on saying so until it is back:

```
Office is offline
Office is still offline: Current Downtime 6 minutes
Office is still offline: Current Downtime 11 minutes
Office is back online: Total Downtime 13 minutes
```

Each stays on screen for half a minute. Why a box is down — switched off, or
remote control turned off — is not on the notification; it is written to
`kodi.log` with each alert, and **Box status** shows it.

- Every box with an address is pinged once a minute, all at once, from this
  box — the same ping **Box status** uses, so nothing is installed on them.
- A box is offline after **two missed pings in a row**. One miss is as often a
  dropped packet as a box that is off, and alerting on it would mean
  "offline" then "back online" a minute later.
- The reminder comes every **5 minutes** until the box answers
  (**Settings → Alerts → Remind every**), with the downtime so far, and
  "back online" once, with the total.
- A box rebooted from Transit is left out for five minutes, since it is meant
  to be off for one.
- Alerts are shown even with Transit's notifications switched off: those are
  about copies finishing, and this is a box being down.

It runs as a Kodi service on **this** box, starting when Kodi does (after
half a minute, so the network is up first), so Kodi has to be running here for
the alerts to come. **Settings → Alerts** switches it off.

### Watching from a box that is always on

To have the alerts on a LibreELEC box rather than a machine that is not always
running, install Transit there too and give it the same box list. The list is
`places.json` in Transit's data folder, so it can be copied:

- Windows: `%APPDATA%\Kodi\userdata\addon_data\script.paragon.transit\places.json`
- LibreELEC: `/storage/.kodi/userdata/addon_data/script.paragon.transit/places.json`,
  which is `\\<box>\Userdata\addon_data\script.paragon.transit\` over the
  network

A copied list names the box it is copied to as one of the boxes. Transit
recognises its own address and leaves it out of the alerts and Box status, so
it never pings itself. The remote control port, username and password are
settings, not part of the list, so set them again on the new box if they are
not the defaults.

## Watching the network

Beyond the Kodi boxes, Transit watches the network they all hang off, so that
when things drop there is a record of which link it was. Once a minute it
checks, from the inside out:

| Check | A failure here means |
|---|---|
| This box's own address | its own cable or Wi-Fi |
| The router (10.0.0.1) | the local network: router, switch, cable or Wi-Fi |
| The internet (1.1.1.1 and 8.8.8.8) | router fine, internet not: the ISP or the modem |
| Name lookups (DNS) | internet fine, names not: DNS — and whose, below |
| The NAS (10.0.0.39), up to three devices | that device |
| Each Kodi box | that box |

DNS is asked three ways at once: this machine's own lookups (what its
programs get), and one question each straight to the router's DNS and to
1.1.1.1. So a DNS outage says whose it was — "the router's DNS is not
answering (1.1.1.1 is)", or "this machine's lookups fail, though the router's
DNS answers" — in the log and the history. A router that has never answered a
DNS question is taken not to run DNS, and is never counted against it.

A failure only counts at the first link that failed: with the router down,
the internet, the NAS and every box fail too, and only **Router is offline**
is said. The alerts read like the box alerts — "Internet is offline", "still
offline: Current Downtime …", "back online: Total Downtime …" — and the
**Alerts** switch covers them all.

Each check is a *knock*: a connection opened to a port and closed again,
three times, for a reply time and how many were lost. A device that answers
at all, even to refuse, is up. It is the same on LibreELEC and Windows and
needs no privileges, which the ping command does not offer. Slow replies and
lost knocks are recorded but not alerted on: they are clues, not outages.

**Network…** (plain menu, top of Boxes and slots, Settings → Network, or
`RunScript(script.paragon.transit,action=network)`) shows every link now, and
**History…** what has dropped:

```
Today 07:12 - 07:26  Internet down, router OK - 14 minutes - the ISP or the modem
Today 07:40 - 07:40  Router unreachable - brief drop - the local network: ...
Today 08:05 - 08:09  Router slow: 450 ms, 1 of 3 lost - 4 minutes
```

Every check is also written to a CSV a day, kept for 14 days, in
`addon_data/script.paragon.transit/network/` — from a PC,
`\\10.0.0.99\Userdata\addon_data\script.paragon.transit\network\` — for
showing whoever needs to see that the drops were on their side.

**Settings → Network** holds the router, up to three other devices (the NAS
to start with), and how many days to keep. Run it on a box that is always on
and, if possible, on a cable: a box on Wi-Fi cannot tell its own Wi-Fi
dropping from the network dropping.

What it cannot see is traffic. Which device was using the bandwidth, or Wi-Fi
signal on other devices, is the router's to know; its own log is the place
for that.

## Its own menu background

Under **skin.paragon**, Transit's menus are drawn over `TRANSIT SLOT BG.png`
rather than the `SETTINGS BG.png` every other list uses. Every select list in
Kodi shares one dialog, so Transit tells the skin it is on screen: it sets
`Window(Home).Property(ParagonTransit.Running)` when it starts and clears it
when it finishes, including when something goes wrong part-way. Under any
other skin nothing reads it and nothing changes.

## Installing

Kodi 17.6 (Krypton) or later. No dependencies — everything is standard library
plus the Kodi API.

```bash
cd /storage/.kodi/addons
git clone https://github.com/Aryez/script.paragon.transit
```

Restart Kodi. Updating is `git pull` in that folder and another restart, since
Kodi caches imported Python modules.

Boxes and slots set up while this was a menu inside **Paragon Home** are
carried over on first run. Paragon Home keeps its own copy — nothing is moved
or deleted — so an older installation of it goes on working.

## Tests

```bash
python3 tests/test_transit.py    # 364 tests, off-device
python3 tests/check_py2.py       # nothing Kodi 17.6's Python 2.7 cannot parse
python3 tests/validate_addon.py  # addon.xml and settings.xml agree with the code
```

## Licence

GPL-3.0
