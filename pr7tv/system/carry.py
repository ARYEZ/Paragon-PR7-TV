"""What a standalone box takes over from the Paragon TV box it replaces, and settling it in.

Taken (paths in LibreELEC's /storage, put at the same places in the new /storage):

- Paragon TV's data folder (settings, channels, history) and the channel logos;
- skin.paragon's Bebas Neue and genre pictures, into the data folder's fonts/ and skin/flags/genre (where
  PR7-TV looks; never part of PR7-TV's code: the font's licence, the pictures' size);
- root's SSH keys (.ssh: the master's push key, the keys the satellites let in);
- the box's name, time zone and fixed network address (LibreELEC's .cache/hostname, .cache/timezone,
  .cache/connman) and Kodi's sound output (guisettings.xml);
- Paragon Home's data (the master's: devices, scenes, sequences, the web remote's settings and PIN), which PR7-TV
  runs from its own copy of the add-on (pr7tv/paragonhome).

From where: the box's own LibreELEC disk when PR7-TV is installed over it (the installer reads it before
the disk is wiped; `find_storage`), or another box over SSH (the first setup; `fetch`).

`settle` then makes the new system match: name, time zone, network, the shares the channels play from
(pr7tv.json and /etc/fstab), the sound output (pr7tv.json "audio_device"), DATA/logos.
"""

import configparser
import json
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

from . import DATA_REL, LOGOS_REL, MOUNT_ROOT
from .shares import write_sources

# (in the old /storage, in the new /storage)
CARRIED = [
    (DATA_REL, DATA_REL),
    (LOGOS_REL, LOGOS_REL),
    (".kodi/addons/skin.paragon/fonts/BebasNeue.ttf", DATA_REL + "/fonts/BebasNeue.ttf"),
    (".kodi/addons/skin.paragon/media/flags/genre", DATA_REL + "/skin/flags/genre"),
    (".ssh", ".ssh"),
    (".cache/hostname", ".cache/hostname"),
    (".cache/timezone", ".cache/timezone"),
    (".cache/connman", ".cache/connman"),
    # the box's own SSH identity (LibreELEC's sshd keys): a box that takes its own place keeps it
    (".cache/ssh", ".cache/ssh"),
    (".kodi/userdata/guisettings.xml", ".kodi/userdata/guisettings.xml"),
    # Kodi's playlists: a type 0 channel's smart playlist (special://profile/playlists/video/<name>.xsp)
    (".kodi/userdata/playlists", ".kodi/userdata/playlists"),
    # Paragon Home (the master's): its settings, devices, scenes, sequences, the web remote's PIN
    (".kodi/userdata/addon_data/script.paragon.home", ".kodi/userdata/addon_data/script.paragon.home"),
    # Paragon Transit: its boxes and slots (places.json), its settings, its network history
    (".kodi/userdata/addon_data/script.paragon.transit", ".kodi/userdata/addon_data/script.paragon.transit"),
    # the box's own Samba shares (LibreELEC's samba.conf, when it has one): what smb://<this box>/<Share>/ means to
    # Transit, here and on the other boxes (pr7tv/transit/vfs.py)
    (".config/samba.conf", ".config/samba.conf"),
]

FSTAB_MARK = "# Paragon PR7-TV: the shares the channels play from"
NFS_OPTIONS = "rw,soft,timeo=150,retrans=3,_netdev,nofail,x-systemd.automount,x-systemd.mount-timeout=30"


def has_paragon(storage):
    return os.path.isfile(os.path.join(storage, DATA_REL, "settings2.xml"))


def copy(old, new):
    """Everything in CARRIED that `old` (a /storage) has, into `new`. What was copied (old paths)."""
    copied = []
    for source, target in CARRIED:
        src, dst = os.path.join(old, source), os.path.join(new, target)
        if not os.path.lexists(src):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.isdir(src) and not os.path.islink(src):
            shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst, follow_symlinks=False)
        copied.append(source)
    return copied


def find_storage(lsblk_json):
    """LibreELEC's storage partitions (ext4 labelled STORAGE) in `lsblk -J -p -o PATH,LABEL,FSTYPE`'s output."""
    found = []

    def walk(devices):
        for device in devices or []:
            if (device.get("label") or "").upper() == "STORAGE" and device.get("fstype") == "ext4":
                found.append(device["path"])
            walk(device.get("children"))

    walk(json.loads(lsblk_json).get("blockdevices"))
    return found


def fetch(host, password, new, run=subprocess.run):
    """CARRIED from another box over SSH (root, its password), into `new`. What came (old paths); a box
    without Paragon TV's data raises OSError with why."""
    env = dict(os.environ, SSHPASS=password)
    ssh = ["-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=10",
           "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR"]
    probe = run(["sshpass", "-e", "ssh"] + ssh + ["root@%s" % host, "test -f /storage/%s/settings2.xml" % DATA_REL],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if probe.returncode == 5 or b"denied" in (probe.stderr or b"").lower():
        raise OSError("the password wasn't accepted")
    if probe.returncode == 1:
        raise OSError("%s has no Paragon TV data" % host)
    if probe.returncode != 0:
        raise OSError("can't reach %s over SSH (is SSH on?)" % host)
    copied = []
    for source, target in CARRIED:
        dst = os.path.join(new, target)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        result = run(["sshpass", "-e", "scp", "-r", "-p", "-q"] + ssh + ["root@%s:/storage/%s" % (host, source), dst],
                     env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode == 0:
            copied.append(source)
    if DATA_REL not in copied:
        raise OSError("couldn't copy Paragon TV's data from %s" % host)
    return copied


# -- settling in --------------------------------------------------------------------------------------------

def read_hostname(storage):
    try:
        with open(os.path.join(storage, ".cache/hostname"), encoding="utf-8") as handle:
            name = handle.read().strip()
    except OSError:
        return None
    return name if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,62}", name) else None


def read_timezone(storage):
    try:
        with open(os.path.join(storage, ".cache/timezone"), encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return None
    match = re.search(r"^TIMEZONE=\"?([A-Za-z0-9_+\-/]+)\"?\s*$", text, re.M)
    return match.group(1) if match else None


def local_macs():
    """This machine's network cards' hardware addresses, as connman names its services: "9c5c8e2076e0"."""
    found = set()
    try:
        names = os.listdir("/sys/class/net")
    except OSError:
        return found
    for name in names:
        try:
            with open(os.path.join("/sys/class/net", name, "address"), encoding="ascii") as handle:
                found.add(handle.read().strip().replace(":", "").lower())
        except OSError:
            pass
    return found


def read_network(storage, host=None, macs=None):
    """LibreELEC's (connman's) wired network as this box had it:
    {"address": "10.0.0.11/24", "gateway": ..., "dns": [...]}; None = automatic (DHCP).

    connman keeps a service for every wired card it has seen ("ethernet_<card>_cable"): the owner's master had
    its own card on 10.0.0.99 and an old one on 192.168.1.87, which came first and was taken (2026-12-08). The
    one meant: this machine's own card (installing over the same box; macs: local_macs()), else the one on the
    address the data was copied from (host), else the last one changed (connman's Modified), else the first."""
    root = os.path.join(storage, ".cache/connman")
    try:
        services = sorted(name for name in os.listdir(root) if name.startswith("ethernet_"))
    except OSError:
        return None
    macs = local_macs() if macs is None else {mac.replace(":", "").lower() for mac in macs}
    found = []
    for name in services:
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            parser.read(os.path.join(root, name, "settings"), encoding="utf-8")
        except (configparser.Error, UnicodeDecodeError):
            continue
        if not parser.sections():
            continue
        found.append((name, parser[parser.sections()[0]]))
    card = lambda name: name.split("_")[1].lower() if name.count("_") >= 2 else ""
    chosen = (next((entry for entry in found if card(entry[0]) in macs), None)
              or next((entry for entry in found if host and entry[1].get("IPv4.local_address") == host), None)
              or max(found, key=lambda entry: entry[1].get("Modified", ""), default=None))
    if chosen is None:
        return None
    section = chosen[1]
    if section.get("IPv4.method") != "manual" or not section.get("IPv4.local_address"):
        return None
    dns = [server for server in section.get("Nameservers", "").split(";") if server.strip()]
    address = "%s/%s" % (section["IPv4.local_address"], section.get("IPv4.netmask_prefixlen", "24"))
    gateway = section.get("IPv4.gateway")
    if gateway and not _reachable(address, gateway):
        # a router outside the box's own network can't be used (the owner's CN60: 10.0.0.95/24 with
        # 192.168.1.254 saved): as none, so the setup asks / the router's automatic address is kept
        gateway, dns = None, [server for server in dns if _reachable(address, server)]
    return {"address": address, "gateway": gateway, "dns": dns}


def _reachable(address, other):
    import ipaddress
    try:
        return ipaddress.ip_address(other) in ipaddress.ip_interface(address).network
    except ValueError:
        return False


def read_audio_device(storage):
    """Kodi's sound output (guisettings.xml audiooutput.audiodevice) as mpv names it: "ALSA:hdmi:CARD=PCH,DEV=0"
    -> "alsa/hdmi:CARD=PCH,DEV=0"; Kodi's "@" (its surround-mangled front device) -> ALSA's front / default.
    None for anything else (Kodi's default, PulseAudio)."""
    try:
        root = ET.parse(os.path.join(storage, ".kodi/userdata/guisettings.xml")).getroot()
    except (OSError, ET.ParseError):
        return None
    node = root.find("audiooutput/audiodevice")
    if node is None:
        node = root.find(".//setting[@id='audiooutput.audiodevice']")
    device = (node.text or "").strip().split("|")[0] if node is not None else ""
    if not device.startswith("ALSA:"):
        return None
    name = device[len("ALSA:"):]
    if name in ("@", "default"):
        return "alsa/default"
    if name.startswith("@:"):
        return "alsa/front" + name[1:]
    return "alsa/" + name


def network_file(network):
    lines = ["[Match]", "Name=en* eth*", "", "[Network]"]
    if network:
        lines.append("Address=%s" % network["address"])
        if network.get("gateway"):
            lines.append("Gateway=%s" % network["gateway"])
        else:
            # a fixed address with no way out (the owner's 10.0.0.x boxes): the router's automatic address as well,
            # for the internet (the updates); the boxes and the server stay on the fixed one
            lines.append("DHCP=yes")
        servers = network.get("dns") or ([network["gateway"]] if network.get("gateway") else [])
        lines += ["DNS=%s" % server for server in servers]      # none listed: the router (resolved's fallbacks after)
    else:
        lines.append("DHCP=yes")
    return "\n".join(lines) + "\n"


def fstab_with(fstab, mounts):
    """/etc/fstab's text with its PR7-TV block (after FSTAB_MARK) replaced by these NFS mounts."""
    kept = fstab.split(FSTAB_MARK)[0].rstrip("\n")
    lines = [FSTAB_MARK] + ["%s %s nfs %s 0 0" % (source, local, NFS_OPTIONS) for source, local in mounts]
    return (kept + "\n\n" if kept else "") + "\n".join(lines) + "\n"


def settle(root="/", storage="/storage", takes_place=True, address=None, gateway=None, host=None):
    """The new system made to match what was carried into `storage` (root: the new system's /). What was
    done, as lines for the screen. takes_place: this box replaces the one the data came from, so it takes its
    name and fixed address too (always, installing over the same box); else it keeps its own name and gets
    `address` (e.g. "10.0.0.38", with the old box's mask, gateway and DNS) or an automatic one."""
    done = []
    etc = os.path.join(root, "etc")
    data = os.path.join(storage, DATA_REL)

    name = read_hostname(storage) if takes_place else None
    if name:
        with open(os.path.join(etc, "hostname"), "w", encoding="utf-8") as handle:
            handle.write(name + "\n")
        hosts = os.path.join(etc, "hosts")
        try:
            with open(hosts, encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            text = "127.0.0.1\tlocalhost\n"
        text = re.sub(r"^127\.0\.1\.1\s.*\n?", "", text, flags=re.M).rstrip("\n") + "\n127.0.1.1\t%s\n" % name
        with open(hosts, "w", encoding="utf-8") as handle:
            handle.write(text)
        done.append("Name: %s" % name)

    zone = read_timezone(storage)
    if zone and os.path.exists(os.path.join(root, "usr/share/zoneinfo", zone)):
        localtime = os.path.join(etc, "localtime")
        if os.path.lexists(localtime):
            os.remove(localtime)
        os.symlink("/usr/share/zoneinfo/" + zone, localtime)
        with open(os.path.join(etc, "timezone"), "w", encoding="utf-8") as handle:
            handle.write(zone + "\n")
        done.append("Time zone: %s" % zone)

    network = read_network(storage, host)
    if not takes_place:
        if network and address:
            network = dict(network, address="%s/%s" % (address, network["address"].split("/")[1]))
        elif address:
            network = {"address": address if "/" in address else address + "/24", "gateway": None, "dns": []}
        else:
            network = None
    if network and gateway:
        network = dict(network, gateway=gateway)
    os.makedirs(os.path.join(etc, "systemd/network"), exist_ok=True)
    with open(os.path.join(etc, "systemd/network/10-pr7tv.network"), "w", encoding="utf-8") as handle:
        handle.write(network_file(network))
    done.append("Network: %s" % (network["address"] if network else "automatic"))

    ssh = os.path.join(storage, ".ssh")
    if os.path.isdir(ssh):
        os.chmod(ssh, 0o700)
        for entry in os.listdir(ssh):
            path = os.path.join(ssh, entry)
            if os.path.isfile(path) and not os.path.islink(path):
                os.chmod(path, 0o644 if entry.endswith(".pub") or entry == "known_hosts" else 0o600)
        done.append("SSH keys kept")

    # The box's SSH identity, when it takes the old one's place: the master and the PC know the box by it, and a
    # new one stops the master's push ("REMOTE HOST IDENTIFICATION HAS CHANGED", the owner's satellites
    # 2026-12-08). LibreELEC keeps it in /storage/.cache/ssh; DSA is gone from this OpenSSH.
    identity = os.path.join(storage, ".cache/ssh")
    if takes_place and os.path.isdir(identity):
        kept = []
        for kind in ("rsa", "ecdsa", "ed25519"):
            private = os.path.join(identity, "ssh_host_%s_key" % kind)
            if os.path.isfile(private) and os.path.isfile(private + ".pub"):
                target = os.path.join(etc, "ssh", "ssh_host_%s_key" % kind)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copyfile(private, target)
                os.chmod(target, 0o600)
                shutil.copyfile(private + ".pub", target + ".pub")
                os.chmod(target + ".pub", 0o644)
                kept.append(kind)
        if kept:
            done.append("SSH identity kept")

    if os.path.isdir(os.path.join(data, "cache")):
        mounts = write_sources(data, MOUNT_ROOT)
        fstab = os.path.join(etc, "fstab")
        try:
            with open(fstab, encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            text = ""
        with open(fstab, "w", encoding="utf-8") as handle:
            handle.write(fstab_with(text, mounts))
        for _, local in mounts:
            os.makedirs(os.path.join(root, local.lstrip("/")), exist_ok=True)
        done.append("Shares: %s" % (", ".join(os.path.basename(local) for _, local in mounts) or "none found"))

    audio = read_audio_device(storage)
    if audio and os.path.isdir(data):
        path = os.path.join(data, "pr7tv.json")
        try:
            with open(path, encoding="utf-8") as handle:
                settings = json.load(handle)
        except (OSError, ValueError):
            settings = {}
        settings["audio_device"] = audio
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(settings, handle, indent=1)
        done.append("Sound: %s" % audio)

    logos = os.path.join(data, "logos")
    if os.path.isdir(data) and not os.path.lexists(logos):
        os.makedirs(os.path.join(storage, LOGOS_REL), exist_ok=True)
        os.symlink("/storage/" + LOGOS_REL, logos)
    return done
