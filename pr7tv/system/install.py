"""Install the standalone PR7-TV from the USB stick onto a box's disk, LibreELEC-style.

    python -m pr7tv.system.install            (the stick's session runs it: pr7tv.system.session)

The stick asks which disk, warns that everything on it goes, and then:

1. If the disk (or any disk) holds LibreELEC with Paragon TV, takes its data over (carry.py) into memory first.
2. Wipes the disk: GPT with a BIOS boot partition (1 MiB), an EFI partition (512 MiB) and the system (the rest),
   so the box starts from it with UEFI or legacy BIOS.
3. Copies the stick's system onto it (its squashfs), with the live-boot parts taken out, a new machine id and
   SSH host keys, its own fstab, GRUB for both kinds of firmware (EFI's removable path: nothing written to the
   firmware's boot list, as LibreELEC) and a quiet boot with the splash.
4. Puts the carried data in /storage and settles it (carry.settle), then the box restarts into PR7-TV.

Kernel options: pr7tv.autoinstall=/dev/X installs onto X with no questions (the boot test), pr7tv.test keeps
the serial console and the test's reports on the installed system.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

from . import STORAGE
from . import carry
from .dialog import Dialog, report

MEDIUM = "/run/live/medium"
SQUASHFS = MEDIUM + "/live/filesystem.squashfs"
TARGET = "/mnt/pr7tv-target"
CARRY = "/run/pr7tv-carry"
LIVE_PACKAGES = ["live-boot", "live-boot-initramfs-tools", "live-tools", "live-config", "live-config-systemd"]
MIN_SIZE = 8 * 1000 ** 3


def part(disk, number):
    """The disk's partition N: /dev/sda -> /dev/sda3, /dev/nvme0n1 -> /dev/nvme0n1p3."""
    return "%s%s%d" % (disk, "p" if disk[-1].isdigit() else "", number)


def disks(lsblk_json, medium_disk=None):
    """The disks PR7-TV can go on: [(path, "Model  Size")] from `lsblk -J -b -p -o PATH,TYPE,SIZE,MODEL,RO,RM,TRAN`,
    leaving out the stick it runs from, read-only and small ones."""
    found = []
    for device in json.loads(lsblk_json).get("blockdevices") or []:
        if device.get("type") != "disk" or device.get("path") == medium_disk:
            continue
        if str(device.get("ro")) in ("1", "True", "true") or int(device.get("size") or 0) < MIN_SIZE:
            continue
        if re.match(r"/dev/(loop|zram|ram|sr)", device.get("path", "")):
            continue
        size = int(device["size"]) / 1000 ** 3
        label = "%s  %s" % ((device.get("model") or "Disk").strip(), "%d GB" % size if size < 1000 else "%.1f TB" % (size / 1000))
        found.append((device["path"], label))
    return found


def grub_defaults(test=False):
    cmdline = "quiet splash loglevel=3 vt.global_cursor_default=0"
    if test:
        cmdline += " console=tty1 console=ttyS0,115200 pr7tv.test"
    return ("GRUB_DEFAULT=0\nGRUB_TIMEOUT=0\nGRUB_TIMEOUT_STYLE=hidden\nGRUB_DISTRIBUTOR=\"Paragon PR7-TV\"\n"
            "GRUB_CMDLINE_LINUX_DEFAULT=\"%s\"\nGRUB_CMDLINE_LINUX=\"\"\nGRUB_DISABLE_OS_PROBER=true\n"
            "GRUB_GFXMODE=auto\nGRUB_GFXPAYLOAD_LINUX=keep\n" % cmdline)


def partition_commands(disk):
    return [
        ["wipefs", "-a", "-f", disk],
        ["sgdisk", "--zap-all", disk],
        ["sgdisk", "-n1:0:+1M", "-t1:ef02", "-c1:BIOS", "-n2:0:+512M", "-t2:ef00", "-c2:EFI",
         "-n3:0:0", "-t3:8300", "-c3:PR7TV", disk],
        ["partprobe", disk],
        ["udevadm", "settle"],
        ["mkfs.vfat", "-F", "32", "-n", "EFI", part(disk, 2)],
        ["mkfs.ext4", "-F", "-q", "-L", "PR7TV", part(disk, 3)],
    ]


def chroot_commands(disk, kernel):
    """Inside the copied system (chroot): live parts out, its own identity, the boot."""
    return [
        ["dpkg", "--purge", "--force-depends"] + LIVE_PACKAGES,
        ["sh", "-c", "rm -f /etc/ssh/ssh_host_* && ssh-keygen -A"],
        ["sh", "-c", "rm -f /boot/initrd.img-%s && update-initramfs -c -k %s" % (kernel, kernel)],
        ["grub-install", "--target=i386-pc", "--recheck", disk],
        ["grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi", "--boot-directory=/boot",
         "--removable", "--no-nvram"],
        ["update-grub"],
    ]


class Installer:
    def __init__(self, run=subprocess.run, say=print, test=False):
        self.run_command = run
        self.say = say
        self.test = test

    def run(self, command, chroot=None, **kwargs):
        if chroot:
            command = ["chroot", chroot] + command
        result = self.run_command(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kwargs)
        if result.returncode != 0:
            output = result.stdout.decode("utf-8", "replace") if isinstance(result.stdout, bytes) else (result.stdout or "")
            raise RuntimeError("%s failed:\n%s" % (" ".join(command), output[-1500:]))
        return result.stdout

    def output(self, command):
        out = self.run(command)
        return out.decode("utf-8", "replace").strip() if isinstance(out, bytes) else (out or "").strip()

    # -- 1. what's on the box now ------------------------------------------------------------------

    def carry_from_disks(self, into=CARRY):
        """LibreELEC's Paragon TV data, from whichever STORAGE partition has it, into memory. (old storage, copied)"""
        for device in carry.find_storage(self.output(["lsblk", "-J", "-p", "-o", "PATH,LABEL,FSTYPE"])):
            mount = tempfile.mkdtemp(prefix="pr7tv-old-")
            try:
                self.run(["mount", "-o", "ro", device, mount])
            except RuntimeError:
                os.rmdir(mount)
                continue
            try:
                if carry.has_paragon(mount):
                    os.makedirs(into, exist_ok=True)
                    return device, carry.copy(mount, into)
            finally:
                self.run_command(["umount", mount])
                os.rmdir(mount)
        return None, []

    # -- 2-4. the install -------------------------------------------------------------------------------

    def install(self, disk, carried=CARRY, progress=lambda percent, text: None):
        target = TARGET
        check_medium(progress)        # before anything on the disk is touched
        progress(2, "Preparing the disk")
        for command in partition_commands(disk):
            self.run(command)
        os.makedirs(target, exist_ok=True)
        self.run(["mount", part(disk, 3), target])
        try:
            progress(8, "Copying the system (a few minutes)")
            self.run(["unsquashfs", "-f", "-q", "-n", "-d", target, SQUASHFS])
            progress(70, "Setting it up")
            os.makedirs(os.path.join(target, "boot/efi"), exist_ok=True)
            self.run(["mount", part(disk, 2), os.path.join(target, "boot/efi")])
            for what in ("dev", "proc", "sys"):
                self.run(["mount", "--rbind", "/" + what, os.path.join(target, what)])
                self.run(["mount", "--make-rslave", os.path.join(target, what)])
            self.write_system(disk, target)
            kernel = self.kernel(target)
            for number, command in enumerate(chroot_commands(disk, kernel)):
                progress(72 + 4 * number, "Setting it up")
                self.run(command, chroot=target)
            progress(96, "Putting your channels in place")
            storage = os.path.join(target, STORAGE.lstrip("/"))
            os.makedirs(storage, exist_ok=True)
            done = []
            if os.path.isdir(carried):
                shutil.copytree(carried, storage, symlinks=True, dirs_exist_ok=True)
                done = carry.settle(root=target, storage=storage)
            progress(100, "Done")
            return done
        finally:
            self.run_command(["sync"])
            self.run_command(["umount", "-R", target])

    def kernel(self, target):
        """The copied system's kernel version, its file put in /boot if the squashfs lacks it (its initramfs is
        made afresh, without live-boot: chroot_commands)."""
        versions = sorted(os.listdir(os.path.join(target, "lib/modules")))
        if not versions:
            raise RuntimeError("the system has no kernel")
        kernel = versions[-1]
        vmlinuz = os.path.join(target, "boot", "vmlinuz-" + kernel)
        if not os.path.exists(vmlinuz):
            shutil.copy2(os.path.join(MEDIUM, "live", "vmlinuz"), vmlinuz)
        return kernel

    def write_system(self, disk, target):
        root_uuid = self.output(["blkid", "-s", "UUID", "-o", "value", part(disk, 3)])
        efi_uuid = self.output(["blkid", "-s", "UUID", "-o", "value", part(disk, 2)])
        with open(os.path.join(target, "etc/fstab"), "w", encoding="utf-8") as handle:
            handle.write("UUID=%s / ext4 errors=remount-ro 0 1\nUUID=%s /boot/efi vfat umask=0077 0 1\n"
                         % (root_uuid, efi_uuid))
        with open(os.path.join(target, "etc/default/grub"), "w", encoding="utf-8") as handle:
            handle.write(grub_defaults(self.test))
        with open(os.path.join(target, "etc/machine-id"), "w", encoding="utf-8"):
            pass
        dbus_id = os.path.join(target, "var/lib/dbus/machine-id")
        if os.path.lexists(dbus_id):
            os.remove(dbus_id)


class DamagedStick(RuntimeError):
    def __init__(self, message, stick_fine=False):
        super().__init__(message)
        self.stick_fine = stick_fine


def check_medium(progress=lambda percent, text: None, medium=None):
    """The stick's system file read in full and checked against the ISO's own sha256sum.txt, before the disk is
    erased: a stick written badly (or failing) gave "xz uncompress failed" half-way through the copy, on a
    disk already wiped. DamagedStick if it doesn't match; nothing to check against = carry on."""
    medium = medium or MEDIUM
    try:
        with open(os.path.join(medium, "sha256sum.txt"), encoding="utf-8") as handle:
            sums = handle.read()
    except OSError:
        return False
    match = re.search(r"^([0-9a-f]{64})\s+\.?/?live/filesystem\.squashfs\s*$", sums, re.M)
    if not match:
        return False
    path = os.path.join(medium, "live", "filesystem.squashfs")
    expected = match.group(1)
    first = _hash(path, lambda part: progress(int(2 * part), "Checking the USB stick"))
    if first == expected:
        return True
    # Read again, from the stick itself (not memory's copy of the first read): the same wrong answer = the stick
    # holds a different copy; a different answer = this box reads wrong (its memory or USB).
    _drop_cache(path)
    second = _hash(path, lambda part: progress(int(2 * part), "Checking the USB stick again"))
    report("PR7TV-STICK expected %s read %s then %s" % (expected, first, second))
    if second == expected:
        return True
    if first != second:
        raise DamagedStick("This box read the USB stick twice and got two different answers (%s, then %s; PR7-TV's "
                           "is %s). The stick is fine: this box's memory or USB is giving wrong data. The memory test "
                           "is in the stick's boot menu (Utilities)." % (first[:8], second[:8], expected[:8]),
                           stick_fine=True)
    raise DamagedStick("The USB stick's copy of PR7-TV is damaged: it reads %s each time, PR7-TV's is %s."
                       % (first[:8], expected[:8]))


def _hash(path, progress):
    size = max(os.path.getsize(path), 1)
    digest, done = hashlib.sha256(), 0
    try:
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(4 << 20), b""):
                digest.update(block)
                done += len(block)
                progress(done / size)
    except OSError as error:
        raise DamagedStick("The USB stick couldn't be read (%s)." % error) from error
    return digest.hexdigest()


def _drop_cache(path):
    """Forget what's been read of the file, so it's read from the stick again."""
    try:
        with open(path, "rb") as handle:
            os.posix_fadvise(handle.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        with open("/proc/sys/vm/drop_caches", "w") as handle:
            handle.write("1\n")
    except (OSError, AttributeError):
        pass


def medium_disk(run=subprocess.run):
    """The disk the stick's system was started from (left out of the choice)."""
    result = run(["findmnt", "-n", "-o", "SOURCE", MEDIUM], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    source = (result.stdout or b"").decode().strip()
    if not source:
        return None
    parent = run(["lsblk", "-n", "-d", "-p", "-o", "PKNAME", source], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return (parent.stdout or b"").decode().strip() or source


def cmdline_value(name, cmdline=None):
    if cmdline is None:
        with open("/proc/cmdline", encoding="utf-8") as handle:
            cmdline = handle.read()
    for word in cmdline.split():
        if word == name:
            return ""
        if word.startswith(name + "="):
            return word.split("=", 1)[1]
    return None


def main():
    """The stick's first screen: 0 = run PR7-TV from the stick; otherwise the box restarts or shuts down here."""
    test = cmdline_value("pr7tv.test") is not None
    auto = cmdline_value("pr7tv.autoinstall")
    installer = Installer(test=test)
    dialog = Dialog()
    if auto:
        disk = auto
    else:
        choice = dialog.menu("Paragon PR7-TV", "Welcome to Paragon PR7-TV.", [
            ("install", "Install PR7-TV on this box"),
            ("try", "Run PR7-TV from the USB stick (nothing is kept)"),
            ("off", "Shut down")])
        if choice == "try":
            return 0
        if choice != "install":
            subprocess.run(["systemctl", "poweroff"])
            return 1
        found = disks(installer.output(["lsblk", "-J", "-b", "-p", "-o", "PATH,TYPE,SIZE,MODEL,RO,RM,TRAN"]),
                      medium_disk())
        if not found:
            dialog.message("Paragon PR7-TV", "No disk to install on was found (8 GB or more).")
            return main()
        disk = dialog.menu("Install", "Which disk? Everything on it will be erased.", found)
        if not disk:
            return main()
    report("installer: looking for Paragon TV on the disks")
    old, copied = installer.carry_from_disks()
    if old:
        report("PR7TV-CARRIED %s %s" % (old, " ".join(copied)))
        found_text = "Paragon TV was found on this box (%s): its channels and settings will be kept." % old
    elif carry.has_paragon(CARRY):
        found_text = ("Paragon TV taken from this box before the last try is still in memory: its channels and "
                      "settings will be kept.")
    else:
        found_text = "No Paragon TV was found on this box: you'll be asked to copy it from another box afterwards."
    if not auto:
        answer = dialog.yesno("Install", "%s\n\nErase %s and install Paragon PR7-TV?" % (found_text, disk),
                              yes="Install", no="Back")
        if not answer:
            return main()
    try:
        done = dialog.progress("Installing Paragon PR7-TV",
                               lambda progress: installer.install(disk, progress=progress))
    except DamagedStick as error:
        report("PR7TV-INSTALL-FAILED %s" % error)
        advice = ("Try another box." if error.stick_fine else
                  "Write the ISO to the stick again (balenaEtcher checks what it wrote), or use another stick.")
        dialog.message("Install stopped", "%s\n\nNothing on this box was changed. %s" % (error, advice))
        return 1
    except RuntimeError as error:
        report("PR7TV-INSTALL-FAILED %s" % error)
        dialog.message("Install failed", "%s\n\nDon't turn the box off: Paragon TV's data taken from this box is "
                       "still in memory and goes back on with another try." % error)
        return main()
    report("PR7TV-INSTALLED %s %s" % (disk, " | ".join(done)))
    if auto:
        subprocess.run(["systemctl", "poweroff"])
        return 1
    dialog.message("Paragon PR7-TV is installed",
                   "\n".join(done + ["", "Take the USB stick out; the box restarts into PR7-TV."]))
    subprocess.run(["systemctl", "reboot"])
    return 1


if __name__ == "__main__":
    sys.exit(main())
