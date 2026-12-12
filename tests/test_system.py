"""The standalone box's parts (pr7tv/system): the carry-over from LibreELEC, the installer's plan, the first
setup, the updates and the sound output."""

import hashlib
import io
import json
import os
import subprocess
import tarfile

import pytest

from pr7tv.system import DATA_REL, LOGOS_REL, audio, carry, install, setup, update

CHANNEL = ("#EXTM3U\n#EXTINF:1309,American Dad!//5x01//\nnfs://10.0.0.39/mnt/user/TELEVISION/American Dad!/a.mkv\n"
           "#EXTINF:200,Song//x//\nnfs://10.0.0.39/mnt/user/AUDIO/x/a.mp3\n"
           "#EXTINF:200,Song//y//\nnfs://10.0.0.39/mnt/user/AUDIO/x/b.flac\n")
GUISETTINGS = ("<settings><audiooutput><audiodevice>ALSA:hdmi:CARD=PCH,DEV=1</audiodevice>"
               "<passthrough>false</passthrough></audiooutput></settings>")
CONNMAN = ("[ethernet_001e06301234_cable]\nName=Wired\nAutoConnect=true\nIPv4.method=manual\n"
           "IPv4.netmask_prefixlen=24\nIPv4.local_address=10.0.0.11\nIPv4.gateway=10.0.0.1\n"
           "Nameservers=10.0.0.1;8.8.8.8;\n")


def libreelec(storage):
    """A LibreELEC /storage with Paragon TV on it, as the boxes have."""
    data = storage / DATA_REL
    (data / "cache").mkdir(parents=True)
    (data / "settings2.xml").write_text("<settings/>")
    (data / "cache" / "channel_1.m3u").write_text(CHANNEL)
    (storage / LOGOS_REL).mkdir(parents=True)
    (storage / LOGOS_REL / "Cartoons.png").write_bytes(b"png")
    font = storage / ".kodi/addons/skin.paragon/fonts/BebasNeue.ttf"
    font.parent.mkdir(parents=True)
    font.write_bytes(b"ttf")
    (storage / ".ssh").mkdir()
    (storage / ".ssh" / "id_rsa").write_text("key")
    (storage / ".ssh" / "authorized_keys").write_text("master")
    (storage / ".cache/connman/ethernet_001e06301234_cable").mkdir(parents=True)
    (storage / ".cache/connman/ethernet_001e06301234_cable/settings").write_text(CONNMAN)
    (storage / ".cache/hostname").write_text("Alpha\n")
    (storage / ".cache/timezone").write_text("TIMEZONE=America/New_York\n")
    (storage / ".cache/ssh").mkdir()
    for kind in ("dsa", "rsa", "ed25519"):
        (storage / ".cache/ssh" / ("ssh_host_%s_key" % kind)).write_text("old %s" % kind)
        (storage / ".cache/ssh" / ("ssh_host_%s_key.pub" % kind)).write_text("old %s pub" % kind)
    (storage / ".kodi/userdata/guisettings.xml").write_text(GUISETTINGS)
    return storage


def new_root(tmp_path):
    root = tmp_path / "new"
    (root / "etc").mkdir(parents=True)
    (root / "etc/fstab").write_text("UUID=abc / ext4 errors=remount-ro 0 1\n")
    (root / "etc/hosts").write_text("127.0.0.1\tlocalhost\n127.0.1.1\tpr7tv\n")
    (root / "usr/share/zoneinfo/America").mkdir(parents=True)
    (root / "usr/share/zoneinfo/America/New_York").write_bytes(b"TZif")
    return root


def test_carrying_libreelecs_paragon_tv_over(tmp_path):
    old = libreelec(tmp_path / "old")
    root = new_root(tmp_path)
    storage = root / "storage"
    copied = carry.copy(str(old), str(storage))
    assert DATA_REL in copied and ".ssh" in copied and ".kodi/addons/skin.paragon/media/flags/genre" not in copied
    assert (storage / DATA_REL / "fonts/BebasNeue.ttf").read_bytes() == b"ttf"     # where PR7-TV looks for it
    assert carry.has_paragon(str(storage))
    done = carry.settle(root=str(root), storage=str(storage))
    assert done == ["Name: Alpha", "Time zone: America/New_York", "Network: 10.0.0.11/24", "SSH keys kept",
                    "SSH identity kept", "Shares: AUDIO, TELEVISION", "Sound: alsa/hdmi:CARD=PCH,DEV=1"]
    # the box's LibreELEC SSH identity, so the master and the PC still know it (not DSA: OpenSSH dropped it)
    assert (root / "etc/ssh/ssh_host_ed25519_key").read_text() == "old ed25519"
    assert oct((root / "etc/ssh/ssh_host_rsa_key").stat().st_mode & 0o777) == "0o600"
    assert (root / "etc/ssh/ssh_host_rsa_key.pub").read_text() == "old rsa pub"
    assert not (root / "etc/ssh/ssh_host_dsa_key").exists()
    assert (root / "etc/hostname").read_text() == "Alpha\n"
    assert (root / "etc/hosts").read_text() == "127.0.0.1\tlocalhost\n127.0.1.1\tAlpha\n"
    assert os.readlink(root / "etc/localtime") == "/usr/share/zoneinfo/America/New_York"
    network = (root / "etc/systemd/network/10-pr7tv.network").read_text()
    assert "Address=10.0.0.11/24\nGateway=10.0.0.1\nDNS=10.0.0.1\nDNS=8.8.8.8\n" in network
    fstab = (root / "etc/fstab").read_text()
    assert fstab.startswith("UUID=abc / ext4")
    assert "10.0.0.39:/mnt/user/TELEVISION /mnt/pr7tv/TELEVISION nfs rw,soft," in fstab
    assert (root / "mnt/pr7tv/AUDIO").is_dir()
    settings = json.loads((storage / DATA_REL / "pr7tv.json").read_text())
    assert settings["music"] == [{"local": "/mnt/pr7tv/AUDIO", "recorded": "nfs://10.0.0.39/mnt/user/AUDIO"}]
    assert settings["audio_device"] == "alsa/hdmi:CARD=PCH,DEV=1"
    assert os.readlink(storage / DATA_REL / "logos") == "/storage/" + LOGOS_REL
    assert oct((storage / ".ssh/id_rsa").stat().st_mode & 0o777) == "0o600"
    # settling again (a second copy) replaces PR7-TV's fstab block, doesn't add another
    carry.settle(root=str(root), storage=str(storage))
    assert (root / "etc/fstab").read_text().count(carry.FSTAB_MARK) == 1


def test_copying_from_a_box_that_stays_on(tmp_path):
    old = libreelec(tmp_path / "old")
    root = new_root(tmp_path)
    storage = root / "storage"
    carry.copy(str(old), str(storage))
    done = carry.settle(root=str(root), storage=str(storage), takes_place=False, address="10.0.0.38")
    assert not any(line.startswith("Name:") for line in done) and "Network: 10.0.0.38/24" in done
    assert "SSH identity kept" not in done and not (root / "etc/ssh").exists()   # its own, not the other box's
    assert "127.0.1.1\tpr7tv" in (root / "etc/hosts").read_text()
    assert "Address=10.0.0.38/24\nGateway=10.0.0.1\n" in (root / "etc/systemd/network/10-pr7tv.network").read_text()
    carry.settle(root=str(root), storage=str(storage), takes_place=False)
    assert "DHCP=yes" in (root / "etc/systemd/network/10-pr7tv.network").read_text()


def test_a_fixed_address_with_no_way_out_asks_for_the_router(tmp_path):
    storage = libreelec(tmp_path / "s")
    settings = storage / ".cache/connman/ethernet_001e06301234_cable/settings"
    settings.write_text(CONNMAN.replace("IPv4.gateway=10.0.0.1\n", ""))
    dialog = StandInDialog([False, "10.0.0.37", "10.0.0.1"])
    assert setup.identity(dialog, "10.0.0.99", str(storage)) == (False, "10.0.0.37", "10.0.0.1")
    root = new_root(tmp_path)
    carry.copy(str(storage), str(root / "storage"))
    carry.settle(root=str(root), storage=str(root / "storage"), takes_place=False, address="10.0.0.37", gateway="10.0.0.1")
    network = (root / "etc/systemd/network/10-pr7tv.network").read_text()
    assert "Address=10.0.0.37/24\nGateway=10.0.0.1\n" in network and "DHCP" not in network
    assert setup.identity(StandInDialog([False, "10.0.0.37", ""]), "x", str(storage)) == (False, "10.0.0.37", None)


def test_what_kodi_and_libreelec_wrote(tmp_path):
    storage = tmp_path / "s"
    (storage / ".kodi/userdata").mkdir(parents=True)
    guisettings = storage / ".kodi/userdata/guisettings.xml"
    for kodi, mpv in (("ALSA:@:CARD=PCH,DEV=0", "alsa/front:CARD=PCH,DEV=0"), ("ALSA:@", "alsa/default"),
                      ("PULSE:Default", None), ("ALSA:hdmi:CARD=HDMI,DEV=0|HDMI", "alsa/hdmi:CARD=HDMI,DEV=0")):
        guisettings.write_text("<settings><audiooutput><audiodevice>%s</audiodevice></audiooutput></settings>" % kodi)
        assert carry.read_audio_device(str(storage)) == mpv
    assert carry.read_network(str(storage)) is None                        # no connman: automatic
    (storage / ".cache/connman/ethernet_x_cable").mkdir(parents=True)
    (storage / ".cache/connman/ethernet_x_cable/settings").write_text("[ethernet_x_cable]\nIPv4.method=dhcp\n")
    assert carry.read_network(str(storage)) is None
    assert carry.network_file(None).endswith("[Network]\nDHCP=yes\n")
    # a saved router outside the box's own network (the owner's CN60) counts as none
    (storage / ".cache/connman/ethernet_x_cable/settings").write_text(
        "[ethernet_x_cable]\nIPv4.method=manual\nIPv4.local_address=10.0.0.95\nIPv4.netmask_prefixlen=24\n"
        "IPv4.gateway=192.168.1.254\nNameservers=192.168.1.254;\n")
    assert carry.read_network(str(storage)) == {"address": "10.0.0.95/24", "gateway": None, "dns": []}
    no_way_out = carry.network_file({"address": "10.0.0.37/24", "gateway": None, "dns": []})
    assert "Address=10.0.0.37/24\nDHCP=yes\n" in no_way_out and "Gateway" not in no_way_out
    # the owner's master (2026-12-08): an old card on 192.168.1.87 saved before its own on 10.0.0.99
    connman = storage / ".cache/connman"
    for card, address, gateway, modified in (("54ab3a0df26f", "192.168.1.87", "192.168.1.254", "2019-03-01T10:00:00Z"),
                                             ("9c5c8e2076e0", "10.0.0.99", "10.0.0.1", "2018-01-01T10:00:00Z")):
        (connman / ("ethernet_%s_cable" % card)).mkdir()
        (connman / ("ethernet_%s_cable" % card) / "settings").write_text(
            "[ethernet_%s_cable]\nModified=%s\nIPv4.method=manual\nIPv4.netmask_prefixlen=24\n"
            "IPv4.local_address=%s\nIPv4.gateway=%s\n" % (card, modified, address, gateway))
    (connman / "ethernet_x_cable").rename(connman / "wifi_x_managed_psk")
    master = {"address": "10.0.0.99/24", "gateway": "10.0.0.1", "dns": []}
    assert carry.read_network(str(storage), macs={"9c:5c:8e:20:76:e0"}) == master        # installing over it
    assert carry.read_network(str(storage), "10.0.0.99", macs=set()) == master             # copied from it
    assert carry.read_network(str(storage), macs=set())["address"] == "192.168.1.87/24"    # else the last changed
    (storage / ".cache/hostname").write_text("bad name!\n")
    assert carry.read_hostname(str(storage)) is None
    lsblk = json.dumps({"blockdevices": [{"path": "/dev/sda", "label": None, "fstype": None, "children": [
        {"path": "/dev/sda1", "label": "SYSTEM", "fstype": "vfat"},
        {"path": "/dev/sda2", "label": "STORAGE", "fstype": "ext4"}]}, {"path": "/dev/sdb", "fstype": "iso9660"}]})
    assert carry.find_storage(lsblk) == ["/dev/sda2"]


def test_copying_from_another_box_over_ssh(tmp_path):
    calls = []

    def run(command, env=None, **kwargs):
        calls.append(command)
        assert env["SSHPASS"] == "libreelec"
        if command[2] == "ssh":
            return subprocess.CompletedProcess(command, 0, b"", b"")
        source = command[-2].split(":", 1)[1]
        return subprocess.CompletedProcess(command, 0 if "flags/genre" not in source else 1, b"", b"")

    copied = carry.fetch("10.0.0.11", "libreelec", str(tmp_path), run=run)
    assert DATA_REL in copied and ".kodi/addons/skin.paragon/media/flags/genre" not in copied
    assert calls[0][-1] == "test -f /storage/%s/settings2.xml" % DATA_REL
    assert calls[1][-2:] == ["root@10.0.0.11:/storage/" + DATA_REL, str(tmp_path / DATA_REL)]
    for code, stderr, why in ((5, b"", "password"), (255, b"Permission denied", "password"), (1, b"", "no Paragon TV"),
                              (255, b"No route to host", "reach")):
        with pytest.raises(OSError, match=why):
            carry.fetch("x", "libreelec", str(tmp_path), run=lambda c, **k: subprocess.CompletedProcess(c, code, b"", stderr))


def test_the_installers_disks_and_plan():
    assert install.part("/dev/sda", 3) == "/dev/sda3" and install.part("/dev/nvme0n1", 2) == "/dev/nvme0n1p2"
    assert install.part("/dev/mmcblk0", 1) == "/dev/mmcblk0p1"
    lsblk = json.dumps({"blockdevices": [
        {"path": "/dev/sda", "type": "disk", "size": 128035676160, "model": "SanDisk SSD ", "ro": False},
        {"path": "/dev/sdb", "type": "disk", "size": 16008609792, "model": "USB Stick", "ro": False},
        {"path": "/dev/sdc", "type": "disk", "size": 2000000000, "model": "Tiny", "ro": False},
        {"path": "/dev/sr0", "type": "rom", "size": 900000000, "model": "DVD", "ro": True},
        {"path": "/dev/zram0", "type": "disk", "size": 9000000000, "model": None, "ro": False}]})
    assert install.disks(lsblk, medium_disk="/dev/sdb") == [("/dev/sda", "SanDisk SSD  128 GB")]
    commands = install.partition_commands("/dev/nvme0n1")
    assert ["mkfs.ext4", "-F", "-q", "-L", "PR7TV", "/dev/nvme0n1p3"] in commands
    assert any("-t1:ef02" in c for c in commands) and any("-t2:ef00" in c for c in commands)
    inside = install.chroot_commands("/dev/sda", "6.12.48+deb13-amd64")
    assert inside[0][:3] == ["dpkg", "--purge", "--force-depends"] and "live-boot" in inside[0]
    assert ["grub-install", "--target=i386-pc", "--recheck", "/dev/sda"] in inside
    assert any("--removable" in c and "--no-nvram" in c for c in inside)
    assert "GRUB_TIMEOUT=0" in install.grub_defaults() and "pr7tv.test" not in install.grub_defaults()
    assert "console=ttyS0,115200 pr7tv.test" in install.grub_defaults(test=True)
    assert install.cmdline_value("pr7tv.autoinstall", "boot=live pr7tv.autoinstall=/dev/vda quiet") == "/dev/vda"
    assert install.cmdline_value("pr7tv.test", "boot=live pr7tv.test") == ""
    assert install.cmdline_value("pr7tv.test", "boot=live quiet") is None


def test_an_install_end_to_end_with_stand_in_commands(tmp_path, monkeypatch):
    """The installer's steps in order, the carried data in the new /storage, settled."""
    target = tmp_path / "target"
    monkeypatch.setattr(install, "TARGET", str(target))
    medium = tmp_path / "medium"
    (medium / "live").mkdir(parents=True)
    (medium / "live/vmlinuz").write_bytes(b"kernel")
    monkeypatch.setattr(install, "MEDIUM", str(medium))
    carried = libreelec(tmp_path / "carried")
    ran = []

    def run(command, **kwargs):
        ran.append(command)
        if command[0] == "unsquashfs":            # the stick's system, as unpacked
            for folder in ("etc/default", "lib/modules/6.12.48+deb13-amd64", "boot", "usr/share/zoneinfo/America"):
                (target / folder).mkdir(parents=True, exist_ok=True)
            (target / "etc/hosts").write_text("127.0.0.1\tlocalhost\n")
            (target / "usr/share/zoneinfo/America/New_York").write_bytes(b"TZif")
        if command[0] == "blkid":
            return subprocess.CompletedProcess(command, 0, b"uuid-of-" + command[-1].encode(), b"")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    progress = []
    done = install.Installer(run=run).install("/dev/vda", carried=str(carried),
                                              progress=lambda p, t: progress.append(p))
    names = [c[0] if c[0] != "chroot" else "chroot " + c[2] for c in ran]
    assert names.index("wipefs") < names.index("unsquashfs") < names.index("chroot dpkg") < names.index("chroot update-grub")
    assert names[-2:] == ["sync", "umount"]
    assert (target / "etc/fstab").read_text().startswith("UUID=uuid-of-/dev/vda3 / ext4")
    assert (target / "boot/vmlinuz-6.12.48+deb13-amd64").read_bytes() == b"kernel"
    assert (target / "etc/machine-id").read_text() == ""
    assert (target / "storage" / DATA_REL / "settings2.xml").exists() and "Name: Alpha" in done
    assert progress[0] == 2 and progress[-1] == 100


def test_the_stick_is_checked_before_the_disk_is_touched(tmp_path, monkeypatch):
    import hashlib as h
    medium = tmp_path / "medium"
    (medium / "live").mkdir(parents=True)
    (medium / "live/filesystem.squashfs").write_bytes(b"system" * 1000)
    good = h.sha256(b"system" * 1000).hexdigest()
    (medium / "sha256sum.txt").write_text("%s  ./live/filesystem.squashfs\n%s  ./live/vmlinuz\n" % (good, "0" * 64))
    assert install.check_medium(medium=str(medium)) is True
    (medium / "live/filesystem.squashfs").write_bytes(b"systen" * 1000)          # one byte off
    with pytest.raises(install.DamagedStick) as caught:
        install.check_medium(medium=str(medium))
    assert not caught.value.stick_fine and "reads " in str(caught.value) and good[:8] in str(caught.value)
    # a box that reads differently each time: its fault, not the stick's
    answers = iter(["a" * 64, "b" * 64])
    monkeypatch.setattr(install, "_hash", lambda path, progress: next(answers))
    with pytest.raises(install.DamagedStick) as caught:
        install.check_medium(medium=str(medium))
    assert caught.value.stick_fine and "two different answers" in str(caught.value)
    # a second read that comes out right (a passing glitch): carry on
    answers = iter(["a" * 64, good])
    assert install.check_medium(medium=str(medium)) is True
    monkeypatch.undo()
    monkeypatch.setattr(install, "MEDIUM", str(medium))
    ran = []
    with pytest.raises(install.DamagedStick):
        install.Installer(run=lambda c, **k: ran.append(c)).install("/dev/sda")
    assert ran == []                                  # nothing wiped
    assert install.check_medium(medium=str(tmp_path / "none")) is False


def test_a_failing_install_step_stops_it(tmp_path, monkeypatch):
    monkeypatch.setattr(install, "TARGET", str(tmp_path / "t"))
    failing = lambda c, **k: subprocess.CompletedProcess(c, 1 if c[0] == "sgdisk" else 0, b"Problem opening", b"")
    with pytest.raises(RuntimeError, match="sgdisk --zap-all /dev/sda failed:\nProblem opening"):
        install.Installer(run=failing).install("/dev/sda")


class StandInDialog:
    def __init__(self, answers):
        self.answers = list(answers)
        self.messages = []

    def menu(self, title, text, items):
        return self.answers.pop(0)

    def ask(self, title, text, default="", password=False):
        return self.answers.pop(0)

    def message(self, title, text):
        self.messages.append((title, text))

    def yesno(self, title, text, yes="Yes", no="No"):
        return self.answers.pop(0)

    def progress(self, title, work):
        return work(lambda percent, text: None)


def test_the_first_setup(tmp_path):
    storage = tmp_path / "storage"
    tried = []

    def fetch(host, password, into):
        tried.append((host, password))
        if password != "libreelec":
            raise OSError("the password wasn't accepted")
        libreelec(storage)
        return [DATA_REL]

    # copying from a box that stays on: not replacing it, an address of its own
    dialog = StandInDialog(["copy", "10.0.0.11", "wrong", "copy", "10.0.0.11", "libreelec", False, "10.0.0.11", "10.0.0.38"])
    settled = []
    assert setup.main(dialog, fetch=fetch,
                      settle=lambda root, storage, takes_place, address, gateway, host=None: settled.append((takes_place, address)) or ["Name: Alpha"],
                      apply=lambda: None, storage=str(storage)) == 0
    assert settled == [(False, "10.0.0.38")]
    assert ("This box's address", "10.0.0.11 isn't an address this box can have.") in dialog.messages
    dialog.messages = [m for m in dialog.messages if m[0] != "This box's address"]
    assert tried == [("10.0.0.11", "wrong"), ("10.0.0.11", "libreelec")]
    assert dialog.messages == [("Couldn't copy", "the password wasn't accepted"), ("Copied from 10.0.0.11", "Name: Alpha")]
    off = []
    assert setup.main(StandInDialog(["off"]), storage=str(tmp_path / "empty"), poweroff=lambda: off.append(1)) == 1
    assert off == [1]


# -- updates ---------------------------------------------------------------------------------------------------

def release_tarball(version, requirements="mpv>=1.0\n"):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, text in (("pr7tv/__init__.py", '__version__ = "%s"\n' % version), ("requirements.txt", requirements)):
            data = text.encode()
            info = tarfile.TarInfo("pr7tv-%s/%s" % (version, name))
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class Server:
    """GitHub's releases, standing in: the manifest and the files."""

    def __init__(self, version, tarball, sha=None):
        self.files = {"pr7tv-update.json": json.dumps({"version": version, "file": "pr7tv-%s.tar.gz" % version,
                                                       "sha256": sha or hashlib.sha256(tarball).hexdigest()}).encode(),
                      "pr7tv-%s.tar.gz" % version: tarball}
        self.asked = []

    def __call__(self, url, timeout=None):
        self.asked.append(url)
        return io.BytesIO(self.files[url.rsplit("/", 1)[1]])


def installed(root, version):
    release = root / "releases" / version
    (release / "pr7tv").mkdir(parents=True)
    (root / "venvs" / "abc").mkdir(parents=True)
    os.symlink("../../venvs/abc", release / "venv")
    os.symlink("releases/" + version, root / "current")


def test_an_update_made_ready_then_used(tmp_path):
    root = tmp_path / "opt"
    installed(root, "0.0.27")
    venvs = []
    server = Server("0.0.28", release_tarball("0.0.28"))
    assert update.check(str(root), opener=server, venv=lambda path, req: (venvs.append(path), os.makedirs(path))) == "0.0.28"
    assert server.asked[0] == update.MANIFEST_URL
    assert server.asked[1] == "https://github.com/ARYEZ/Paragon-PR7-TV/releases/download/v0.0.28/pr7tv-0.0.28.tar.gz"
    assert os.readlink(root / "next") == "releases/0.0.28"
    assert (root / "releases/0.0.28/pr7tv/__init__.py").exists() and update.running_version(str(root)) == "0.0.27"
    assert os.path.realpath(root / "releases/0.0.28/venv") == venvs[0]
    # checked again before it's used: nothing downloaded twice
    assert update.check(str(root), opener=Server("0.0.28", b"x", sha="0"), venv=None) == "0.0.28"
    assert update.apply(str(root)) == "0.0.28"
    assert not os.path.lexists(root / "next") and os.readlink(root / "previous") == "releases/0.0.27"
    assert update.check(str(root), opener=Server("0.0.28", b""), venv=None) is None           # up to date
    assert update.roll_back(str(root)) == "0.0.27" and update.roll_back(str(root)) is None
    update.tidy(str(root))
    assert sorted(os.listdir(root / "releases")) == ["0.0.27"] and os.listdir(root / "venvs") == ["abc"]


def test_a_bad_download_is_refused(tmp_path):
    root = tmp_path / "opt"
    installed(root, "0.0.27")
    with pytest.raises(OSError, match="sha256"):
        update.check(str(root), opener=Server("0.0.28", release_tarball("0.0.28"), sha="0" * 64), venv=None)
    assert not os.path.lexists(root / "next")
    assert update.version_key("0.0.10") > update.version_key("0.0.9")


def test_the_same_requirements_share_a_venv(tmp_path):
    root = tmp_path / "opt"
    installed(root, "0.0.27")
    requirements = "mpv>=1.0\n"
    sha = hashlib.sha256(requirements.encode()).hexdigest()
    (root / "venvs" / sha).mkdir()
    (root / "venvs" / sha / update.COMPLETE).write_text("")
    update.check(str(root), opener=Server("0.0.28", release_tarball("0.0.28", requirements)),
                 venv=lambda *a: pytest.fail("made a venv it already had"))
    assert os.path.realpath(root / "releases/0.0.28/venv") == str(root / "venvs" / sha)


# -- sound ---------------------------------------------------------------------------------------------------

def test_the_sound_output(tmp_path):
    asound = tmp_path / "asound"
    for card, card_id, elds in ((0, "PCH", {"eld#2.0": "monitor_present\t\t0\n", "eld#2.1": "monitor_present\t\t1\n"}),):
        (asound / ("card%d" % card)).mkdir(parents=True)
        (asound / ("card%d" % card) / "id").write_text(card_id + "\n")
        for name, text in elds.items():
            (asound / ("card%d" % card) / name).write_text(text)
    data = tmp_path / "data"
    data.mkdir()
    no_amixer = lambda command, **kwargs: (_ for _ in ()).throw(OSError("no amixer"))
    assert audio.hdmi_outputs(str(asound), no_amixer) == [("PCH", 0, False), ("PCH", 1, True)]   # by the ELDs
    tried = []

    def aplay(working):
        def run(command, **kwargs):
            if command[0] == "amixer":
                raise OSError("no amixer")
            tried.append(command[3])
            return subprocess.CompletedProcess(command, 0 if command[3] in working else 1)
        return run

    assert audio.device(str(data), str(asound), run=aplay({"hdmi:CARD=PCH,DEV=1"})) == "alsa/hdmi:CARD=PCH,DEV=1"
    (data / "pr7tv.json").write_text(json.dumps({"audio_device": "alsa/hdmi:CARD=PCH,DEV=1"}))
    tried.clear()
    assert audio.device(str(data), str(asound), run=aplay({"hdmi:CARD=PCH,DEV=0", "hdmi:CARD=PCH,DEV=1"})) == \
        "alsa/hdmi:CARD=PCH,DEV=1"                                    # Kodi's, carried over, with the screen on it
    # the owner's master: Kodi's DEV=0 opens, but the TV is on DEV=1 now: the TV's
    (data / "pr7tv.json").write_text(json.dumps({"audio_device": "alsa/hdmi:CARD=PCH,DEV=0"}))
    assert audio.device(str(data), str(asound), run=aplay({"hdmi:CARD=PCH,DEV=0", "hdmi:CARD=PCH,DEV=1"})) == \
        "alsa/hdmi:CARD=PCH,DEV=1"
    # no screen on any HDMI output (an ELD not filled in yet): Kodi's, as before
    for name in ("eld#2.0", "eld#2.1"):
        (asound / "card0" / name).write_text("monitor_present\t\t0\n")
    assert audio.device(str(data), str(asound), run=aplay({"hdmi:CARD=PCH,DEV=0", "hdmi:CARD=PCH,DEV=1"})) == \
        "alsa/hdmi:CARD=PCH,DEV=0"
    (asound / "card0" / "eld#2.1").write_text("monitor_present\t\t1\n")
    # an analog output carried from Kodi stays first
    (data / "pr7tv.json").write_text(json.dumps({"audio_device": "alsa/front:CARD=PCH,DEV=0"}))
    assert audio.device(str(data), str(asound), run=aplay({"front:CARD=PCH,DEV=0", "hdmi:CARD=PCH,DEV=1"})) == \
        "alsa/front:CARD=PCH,DEV=0"
    # Kodi's name that this system's ALSA hasn't got (the owner's CN60): the HDMI with a screen on it instead
    (data / "pr7tv.json").write_text(json.dumps({"audio_device": "alsa/hdmi:CARD=HDMI,DEV=0"}))
    tried.clear()
    assert audio.device(str(data), str(asound), run=aplay({"hdmi:CARD=PCH,DEV=1"})) == "alsa/hdmi:CARD=PCH,DEV=1"
    assert tried == ["hdmi:CARD=HDMI,DEV=0", "hdmi:CARD=PCH,DEV=1"]
    assert audio.device(str(tmp_path / "none"), str(tmp_path / "none"), run=aplay(set())) == ""

    # the owner's master (2026-12-08): 9 ELDs (eld#2.3 has the TV) for 5 HDMI devices; Kodi's DEV=1 opened and
    # played to nothing. The jack controls say which: pcm=3, ALSA's DEV=0.
    for n in range(9):
        (asound / "card0" / ("eld#2.%d" % n)).write_text("monitor_present\t\t%d\n" % (n == 3))
    amixer = "".join("numid=%d,iface=CARD,name='HDMI/DP,pcm=%d Jack'\n  ; type=BOOLEAN,access=r-------,values=1\n"
                     "  : values=%s\n" % (10 + pcm, pcm, "on" if pcm == 3 else "off") for pcm in (3, 7, 8, 9, 10))
    amixer += "numid=1,iface=MIXER,name='IEC958 Playback Switch'\n  ; type=BOOLEAN,access=rw------,values=1\n" \
              "  : values=on\n"

    def box(command, **kwargs):
        if command[0] == "amixer":
            return subprocess.CompletedProcess(command, 0, stdout=amixer.encode())
        return subprocess.CompletedProcess(command, 0)               # every device opens

    assert audio.hdmi_outputs(str(asound), box) == [("PCH", 0, True)] + [("PCH", n, False) for n in range(1, 5)]
    (data / "pr7tv.json").write_text(json.dumps({"audio_device": "alsa/hdmi:CARD=PCH,DEV=1"}))
    assert audio.device(str(data), str(asound), run=box) == "alsa/hdmi:CARD=PCH,DEV=0"


# -- the screen ----------------------------------------------------------------------------------------------

XRANDR_4K = """Screen 0: minimum 320 x 200, current 3840 x 2160, maximum 16384 x 16384
HDMI-1 connected primary 3840x2160+0+0 (normal left inverted right x axis y axis) 597mm x 336mm
   3840x2160     30.00*+  25.00    24.00    29.97    23.98
   1920x1080     60.00    50.00    59.94    30.00    24.00    29.97    23.98
   1280x720      60.00    50.00    59.94
DP-1 disconnected (normal left inverted right x axis y axis)
"""


def test_the_screen_is_locked_to_1080p60():
    from pr7tv.system import xstart
    assert xstart.choose(XRANDR_4K) == ["--output", "HDMI-1", "--mode", "1920x1080", "--rate", "60.00"]
    assert xstart.choose(XRANDR_4K.replace("60.00    50.00    59.94    30.00", "59.94    50.00"))[-1] == "59.94"
    assert xstart.choose(XRANDR_4K, (2560, 1440, 60.0)) is None             # not offered: left as X set it


NOTHING_CONNECTED = """Screen 0: minimum 320 x 200, current 1024 x 768, maximum 16384 x 16384
DP-1 disconnected primary (normal left inverted right x axis y axis)
HDMI-1 disconnected (normal left inverted right x axis y axis)
HDMI-2 disconnected (normal left inverted right x axis y axis)
"""
TV_CAME = """Screen 0: minimum 320 x 200, current 1024 x 768, maximum 16384 x 16384
DP-1 disconnected primary (normal left inverted right x axis y axis)
HDMI-1 connected (normal left inverted right x axis y axis)
   3840x2160     30.00 +  25.00    24.00
   1920x1080     60.00    50.00    59.94
HDMI-2 disconnected (normal left inverted right x axis y axis)
"""
TV_SHOWING = """Screen 0: minimum 320 x 200, current 1920 x 1080, maximum 16384 x 16384
HDMI-1 connected primary 1920x1080+0+0 (normal left inverted right x axis y axis) 597mm x 336mm
   3840x2160     30.00 +  25.00
   1920x1080     60.00*   50.00    59.94
"""


def test_a_tv_that_comes_after_the_start_gets_its_picture():
    """The owner's master (2026-12-08): the TV wasn't answering when PR7-TV started, X had no screen, a black
    screen until a restart. Watch looks every 3 s and puts the locked mode on the screen that comes."""
    from types import SimpleNamespace
    from pr7tv.system import xstart
    screens, calls = [NOTHING_CONNECTED], []

    def run(command, **_):
        calls.append(command[1:])
        return SimpleNamespace(stdout=screens[0].encode(), returncode=0)

    watch = xstart.Watch(run)
    for _ in range(xstart.Watch.PROBE_EVERY):
        assert watch.tick() is None
    assert ["--query"] in calls and calls.count(["--query"]) == 1      # a real look now and then while dark
    screens[0] = TV_CAME
    assert watch.tick() == ["--output", "HDMI-1", "--mode", "1920x1080", "--rate", "60.00"]
    assert calls[-1] == ["--output", "HDMI-1", "--mode", "1920x1080", "--rate", "60.00"]
    screens[0] = TV_SHOWING
    calls.clear()
    assert watch.tick() is None and calls == [["--current"]]            # showing it: nothing more, no probing
    # a screen without 1920x1080 and no picture at all is still turned on
    assert xstart.choose(TV_CAME.replace("1920x1080", "1280x720")) == ["--output", "HDMI-1", "--auto"]


def test_the_key_tool_prints_what_a_device_sends(tmp_path, capsys, monkeypatch):
    """python -m pr7tv.system.keys: each press as the device's name, the key's name and code (mapping a remote)."""
    import threading
    from pr7tv.system import keys
    fifo = str(tmp_path / "event7")
    os.mkfifo(fifo)
    monkeypatch.setattr(keys, "devices", lambda: [(fifo, "Some USB Remote")])

    def press():
        with open(fifo, "wb") as handle:
            for code, value in ((352, 1), (352, 0), (103, 1)):
                handle.write(keys.EVENT.pack(0, 0, keys.EV_KEY, code, value))
                handle.write(keys.EVENT.pack(0, 0, 0, 0, 0))            # a sync event: not printed
    threading.Timer(0.3, press).start()
    keys.main(["1.5"])
    out = capsys.readouterr().out
    assert "Some USB Remote" in out and "KEY_OK" in out and "code 352 down" in out and "code 352 up" in out
    assert "KEY_UP" in out and "code 103 down" in out


def test_the_setting_tool(tmp_path, capsys):
    """pr7tv.system.setting: Paragon TV settings changed with PR7-TV stopped meanwhile; a name Paragon TV doesn't
    have changes nothing."""
    from pr7tv.engine.config import read_settings_file, write_settings_file
    from pr7tv.system import setting
    write_settings_file(str(tmp_path / "settings.xml"), {"SigmaPhase5StartChannel": "1", "SatelliteMode": "true"})
    ran = []

    def run(command, **kwargs):
        ran.append(command[1])
        return subprocess.CompletedProcess(command, 0)

    assert setting.main(["SigmaPhase5StartChannel=99", "ZetaPhase9EnableChannel=true", "SatelliteMode=true"],
                        data=str(tmp_path), run=run) == 0
    values = read_settings_file(str(tmp_path / "settings.xml"))
    assert values["SigmaPhase5StartChannel"] == "99" and values["ZetaPhase9EnableChannel"] == "true"
    assert values["SatelliteMode"] == "true"
    assert ran == ["is-active", "stop", "start"]
    out = capsys.readouterr().out
    assert "SigmaPhase5StartChannel: 1 -> 99" in out and "1 setting(s) changed" in out   # Zeta 9 was on already
    ran.clear()
    assert setting.main(["SigmaPhase5StartChanel=3"], data=str(tmp_path), run=run) == 1          # a typo
    assert read_settings_file(str(tmp_path / "settings.xml"))["SigmaPhase5StartChannel"] == "99"
    assert ran == ["is-active", "stop", "start"] and "not a Paragon TV setting" in capsys.readouterr().out
    assert setting.main(["oops"], data=str(tmp_path), run=run) == 2


def test_the_power_keys_while_pr7tv_runs(tmp_path):
    """system.power_keys: logind's handle-power-key inhibitor held for PR7-TV's life; the box's own power button
    (ACPI "Power Button", not USB) found and watched: pressed, it shuts the box down; a remote's isn't watched."""
    import threading
    from pr7tv.system import power_keys
    from pr7tv.system.keys import EVENT
    started = []
    power_keys.hold(pid=4242, popen=lambda command, **kwargs: started.append(command) or "holder")
    assert started[0][:4] == ["systemd-inhibit", "--what=handle-power-key", "--who=Paragon PR7-TV", "--mode=block"]
    assert started[0][-4:] == ["tail", "--pid=4242", "-f", "/dev/null"]
    sysfs = tmp_path / "sys"
    for event, name, phys in (("event1", "Power Button", "LNXPWRBN/button/input0"),
                              ("event2", "Power Button", "PNP0C0C/button/input0"),
                              ("event6", "MELE RI System Control", "usb-0000:00:14.0-2/input1"),
                              ("event9", "Power Button", "usb-0000:00:14.0-3/input0")):
        (sysfs / event / "device").mkdir(parents=True)
        (sysfs / event / "device" / "name").write_text(name + "\n")
        (sysfs / event / "device" / "phys").write_text(phys + "\n")
    assert power_keys.box_buttons(str(sysfs), "/dev/input") == ["/dev/input/event1", "/dev/input/event2"]
    read, write = os.pipe()
    pressed = threading.Event()
    power_keys.watch(["x"], pressed.set, opener=lambda path, flags: read)
    os.write(write, EVENT.pack(0, 0, 1, 115, 1) + EVENT.pack(0, 0, 1, 116, 0))      # another key; a release
    assert not pressed.wait(0.3)
    os.write(write, EVENT.pack(0, 0, 1, 116, 1))                                     # the power key, down
    assert pressed.wait(2)


def test_a_raspberry_pis_sound_goes_to_the_hdmi_port_with_the_tv_on_it(tmp_path):
    from pr7tv.system import audio
    asound, drm = tmp_path / "asound", tmp_path / "drm"
    for card, card_id in ((0, "vc4hdmi0"), (1, "vc4hdmi1")):
        (asound / ("card%d" % card)).mkdir(parents=True)
        (asound / ("card%d" % card) / "id").write_text(card_id + "\n")
    for port, status in ((1, "disconnected"), (2, "connected")):        # the TV on the Pi's HDMI 1
        (drm / ("card1-HDMI-A-%d" % port)).mkdir(parents=True)
        (drm / ("card1-HDMI-A-%d" % port) / "status").write_text(status + "\n")
    no_amixer = lambda command, **kwargs: (_ for _ in ()).throw(OSError("no amixer"))
    assert audio.hdmi_outputs(str(asound), no_amixer, str(drm)) == [("vc4hdmi0", 0, False), ("vc4hdmi1", 0, True)]

    def aplay(command, **kwargs):
        if command[0] == "amixer":
            raise OSError("no amixer")
        return type("Done", (), {"returncode": 0})()
    data = tmp_path / "data"
    data.mkdir()
    assert audio.device(str(data), str(asound), aplay, str(drm)) == "alsa/hdmi:CARD=vc4hdmi1,DEV=0"


def test_a_raspberry_pi_5s_own_power_button_is_the_boxs(tmp_path):
    from pr7tv.system import power_keys
    sysfs = tmp_path / "input"
    for event, name, phys in (("event0", "pwr_button", "gpio-keys/input0"), ("event1", "MELE RI System Control",
                                                                           "usb-xhci-hcd.1-1/input1")):
        (sysfs / event / "device").mkdir(parents=True)
        (sysfs / event / "device" / "name").write_text(name + "\n")
        (sysfs / event / "device" / "phys").write_text(phys + "\n")
    assert power_keys.box_buttons(str(sysfs), "/dev/input") == ["/dev/input/event0"]
