"""Boot the standalone image in QEMU (CI, with KVM): install it over a stand-in LibreELEC box, start the installed
box with BIOS and with UEFI, and boot the stick as a person would. Screenshots of what the screen shows.

    python tools/boot_test.py ISO CLIP OUT_DIR

CLIP: a short video (CI makes a test pattern with ffmpeg) put on the stand-in box, which has Paragon TV's data
folder with one channel playing it, its logos, SSH keys, name ("Alpha"), time zone and Kodi's sound setting, on
an ext4 disk labelled STORAGE as LibreELEC's.

1. install: the stick's kernel with pr7tv.autoinstall=/dev/vda pr7tv.test: the installer takes Paragon TV off
   the disk, wipes it, installs, puts the data back and powers off (serial: PR7TV-CARRIED, PR7TV-INSTALLED);
2. bios: the disk started with legacy BIOS: the splash, then PR7-TV playing channel 1 (PR7TV-RUNNING);
3. uefi: the same disk with UEFI firmware (OVMF);
4. stick: the ISO itself with UEFI, through its own boot menu: the installer's first screen.

OUT_DIR gets install.png, bios.png, uefi.png, stick.png, boot/ (frames while starting), the serial logs and
result.txt. Exit code 1 if a step failed.
"""

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

DATA_REL = ".kodi/userdata/addon_data/script.paragontv"
OVMF_CODE = ["/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_CODE.fd", "/usr/share/ovmf/OVMF.fd"]
OVMF_VARS = ["/usr/share/OVMF/OVMF_VARS_4M.fd", "/usr/share/OVMF/OVMF_VARS.fd"]
DISK_SIZE = "12G"
SSH_PORT = 2222        # the machine's SSH, forwarded here


def first(paths):
    return next((p for p in paths if os.path.exists(p)), None)


def stand_in_libreelec(storage: Path, clip: Path):
    """/storage as a LibreELEC box running Paragon TV has it, with one channel playing CLIP."""
    data = storage / DATA_REL
    (data / "cache").mkdir(parents=True)
    (data / "settings2.xml").write_text(
        '<settings>\n    <setting id="Channel_1_1" value="Comedy" />\n    <setting id="Channel_1_changed" value="false" />\n'
        '    <setting id="Channel_1_time" value="0" />\n    <setting id="Channel_1_type" value="3" />\n</settings>\n')
    (data / "settings.xml").write_text('<settings>\n    <setting id="ForceChannelReset" value="false" />\n</settings>\n')
    (data / "cache" / "channel_1.m3u").write_text(
        "#EXTM3U\n#EXTINF:120,PR7-TV boot test//Test pattern//Installed over LibreELEC and playing.\n"
        "/storage/%s/boot-test/clip.mp4\n" % DATA_REL)
    (data / "boot-test").mkdir()                # in the data folder, which the installer carries over whole
    shutil.copy(clip, data / "boot-test" / "clip.mp4")
    (storage / ".kodi/addons/script.paragontv/resources/logos").mkdir(parents=True)
    (storage / ".ssh").mkdir()
    (storage / ".ssh" / "authorized_keys").write_text("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBoottestBoottestBoottestBoottest master\n")
    (storage / ".cache").mkdir()
    (storage / ".cache" / "hostname").write_text("Alpha\n")
    (storage / ".cache" / "timezone").write_text("TIMEZONE=America/New_York\n")
    (storage / ".kodi/userdata/guisettings.xml").write_text(
        "<settings><audiooutput><audiodevice>ALSA:@</audiodevice></audiooutput></settings>\n")


class Machine:
    def __init__(self, args, work: Path, name: str, uefi=False):
        self.work, self.name = work, name
        self.sock = work / (name + ".sock")
        self.serial = work / (name + "-serial.log")
        self.qga = work / (name + "-qga.sock")
        kvm = os.access("/dev/kvm", os.R_OK | os.W_OK)
        base = ["qemu-system-x86_64", "-machine", "q35", "-m", "4096", "-smp", "4",
                *(["-enable-kvm", "-cpu", "host"] if kvm else ["-accel", "tcg"]),
                "-vga", "virtio", "-display", "none", "-serial", "file:%s" % self.serial,
                "-device", "intel-hda", "-device", "hda-duplex",
                "-netdev", "user,id=n,hostfwd=tcp:127.0.0.1:%d-:22" % SSH_PORT, "-device", "virtio-net-pci,netdev=n",
                "-monitor", "unix:%s,server,nowait" % self.sock,
                # the QEMU guest agent (qemu-guest-agent is in the image): the box's own logs
                "-device", "virtio-serial", "-chardev", "socket,path=%s,server=on,wait=off,id=qga0" % self.qga,
                "-device", "virtserialport,chardev=qga0,name=org.qemu.guest_agent.0"]
        if uefi:
            code, varsrc = first(OVMF_CODE), first(OVMF_VARS)
            vars_copy = work / (name + "-vars.fd")
            shutil.copy(varsrc, vars_copy)
            base += ["-drive", "if=pflash,format=raw,readonly=on,file=%s" % code,
                     "-drive", "if=pflash,format=raw,file=%s" % vars_copy]
        self.proc = subprocess.Popen(base + args)
        for _ in range(100):
            if self.sock.exists():
                break
            time.sleep(0.1)

    def hmp(self, command):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.connect(str(self.sock))
            s.settimeout(20)
            out = b""
            while not out.endswith(b"(qemu) "):
                out += s.recv(4096)
            s.sendall(command.encode() + b"\n")
            out = b""
            while not out.endswith(b"(qemu) "):
                chunk = s.recv(4096)
                if not chunk:
                    break
                out += chunk
            return out.decode(errors="replace")

    def screenshot(self, path: Path):
        from PIL import Image
        ppm = self.work / (self.name + ".ppm")
        if ppm.exists():
            ppm.unlink()
        try:
            self.hmp("screendump %s" % ppm)
        except OSError:
            return None
        for _ in range(50):
            if ppm.exists() and ppm.stat().st_size > 0:
                break
            time.sleep(0.1)
        try:
            image = Image.open(ppm)
            image.load()
        except OSError:
            return None
        image.convert("RGB").save(path)
        return image

    def guest(self, command, timeout=60):
        """A shell command run inside the machine by the guest agent: its output ("" if the agent can't)."""
        import base64
        import json

        def ask(s, message):
            s.sendall((json.dumps(message) + "\n").encode())
            data = b""
            while not data.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
            return json.loads(data.decode(errors="replace").strip().splitlines()[-1])

        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(timeout)
                s.connect(str(self.qga))
                ask(s, {"execute": "guest-sync", "arguments": {"id": 7}})
                pid = ask(s, {"execute": "guest-exec", "arguments": {
                    "path": "/bin/sh", "arg": ["-c", command], "capture-output": True}})["return"]["pid"]
                end = time.monotonic() + timeout
                while time.monotonic() < end:
                    status = ask(s, {"execute": "guest-exec-status", "arguments": {"pid": pid}})["return"]
                    if status.get("exited"):
                        out = base64.b64decode(status.get("out-data", "")) + base64.b64decode(status.get("err-data", ""))
                        return out.decode(errors="replace")
                    time.sleep(0.5)
        except (OSError, ValueError, KeyError) as error:
            return "(guest agent: %s)" % error
        return "(guest agent: timed out)"

    def log(self):
        return self.serial.read_text(errors="replace") if self.serial.exists() else ""

    def wait_for(self, text, timeout, frames: Path = None, every=3.0):
        end = time.monotonic() + timeout
        next_frame = 0.0
        while time.monotonic() < end:
            if text in self.log():
                return True
            if self.proc.poll() is not None:
                return text in self.log()
            if frames is not None and time.monotonic() >= next_frame:
                frames.mkdir(parents=True, exist_ok=True)
                image = self.screenshot(frames / ("%s-%03d.png" % (self.name, len(list(frames.glob(self.name + "-*"))))))
                if image is not None:
                    image.thumbnail((480, 270))
                next_frame = time.monotonic() + every
            time.sleep(1)
        return False

    def stop(self):
        if self.proc.poll() is None:
            try:
                self.hmp("quit")
            except OSError:
                pass
            try:
                self.proc.wait(20)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def lit(image):
    """How much of the picture isn't black (0..1)."""
    if image is None:
        return 0.0
    small = image.convert("L").resize((160, 90))
    return sum(1 for p in small.getdata() if p > 24) / (160 * 90)


def in_colour(image):
    """The test pattern shows in its colours: red and blue too, not only green (which is what mpv's picture
    with its colour planes empty looks like)."""
    if image is None:
        return False
    small = image.convert("RGB").resize((160, 90))
    return sum(1 for r, g, b in small.getdata() if r > 60 or b > 60) / (160 * 90) > 0.05


def main():
    iso, clip, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = out / "work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    results, failed = [], False

    def result(ok, text):
        nonlocal failed
        failed = failed or not ok
        results.append(("ok   " if ok else "FAIL ") + text)
        print(results[-1], flush=True)

    # the stick's kernel and initramfs, to start it with the test's kernel options
    listing = subprocess.run(["xorriso", "-indev", str(iso), "-find", "/live", "-type", "f"],
                             capture_output=True, text=True).stdout
    names = [line.strip().strip("'") for line in listing.splitlines() if line.strip().startswith("'/live/")]
    kernel = next(n for n in names if os.path.basename(n).startswith("vmlinuz"))
    initrd = next(n for n in names if os.path.basename(n).startswith("initrd"))
    subprocess.run(["xorriso", "-osirrox", "on", "-indev", str(iso), "-extract", kernel, str(work / "vmlinuz"),
                    "-extract", initrd, str(work / "initrd.img")], check=True, capture_output=True)

    # the stand-in LibreELEC box's disk
    storage = work / "storage"
    stand_in_libreelec(storage, clip)
    disk = work / "disk.img"
    subprocess.run(["mke2fs", "-q", "-t", "ext4", "-L", "STORAGE", "-d", str(storage), str(disk), DISK_SIZE], check=True)
    drive = ["-drive", "file=%s,if=virtio,format=raw" % disk]

    # 1. the install, with no questions
    m = Machine(["-kernel", str(work / "vmlinuz"), "-initrd", str(work / "initrd.img"), "-append",
                 "boot=live quiet console=tty1 console=ttyS0,115200 pr7tv.test pr7tv.autoinstall=/dev/vda",
                 "-cdrom", str(iso)] + drive, work, "install")
    ok = m.wait_for("PR7TV-INSTALLED", 1500, frames=out / "boot", every=10)
    m.screenshot(out / "install.png")
    carried = "PR7TV-CARRIED /dev/vda" in m.log()
    try:
        m.proc.wait(120)
    except subprocess.TimeoutExpired:
        pass
    m.stop()
    log = m.log()
    result(carried, "the installer found Paragon TV on the LibreELEC disk and took it")
    report = next((line[line.index("PR7TV-INSTALL"):] for line in log.splitlines() if "PR7TV-INSTALLED" in line
                   or "PR7TV-INSTALL-FAILED" in line), "(no report)")
    result(ok, "installed: " + report)
    result("Name: Alpha" in log and "Time zone: America/New_York" in log, "the box's name and time zone carried over")
    if not ok:
        (out / "result.txt").write_text("\n".join(results) + "\n")
        print(log[-5000:])
        return 1

    # 2 and 3. the installed box, with BIOS and with UEFI
    for firmware, uefi in (("bios", False), ("uefi", True)):
        m = Machine(drive, work, firmware, uefi=uefi)
        running = m.wait_for("PR7TV-RUNNING", 600, frames=out / "boot", every=2)
        # the channel's picture (software video in QEMU is slow): the best of a minute's screenshots
        shot, best = None, -1.0
        for n in range(6):
            time.sleep(10)
            image = m.screenshot(work / ("%s-%d.png" % (firmware, n)))
            if lit(image) > best:
                shot, best = image, lit(image)
                shutil.copy(work / ("%s-%d.png" % (firmware, n)), out / (firmware + ".png"))
        # what X itself shows, read inside the box (tells a picture X never got from one QEMU didn't show)
        grab = m.guest(
            "cd /opt/pr7tv/current && DISPLAY=:0 XAUTHORITY= ./venv/bin/python -c '"
            "import sys, base64; from PySide6.QtGui import QGuiApplication; from PySide6.QtCore import QBuffer, Qt; "
            "app = QGuiApplication(sys.argv); s = app.primaryScreen(); i = s.grabWindow(0).toImage(); "
            "n = sum(1 for x in range(0, i.width(), 16) for y in range(0, i.height(), 16) if i.pixelColor(x, y).lightness() > 24); "
            "print(\"X screen\", s.geometry(), \"lit samples\", n); b = QBuffer(); b.open(QBuffer.OpenModeFlag.WriteOnly); "
            "i.scaled(640, 400, Qt.AspectRatioMode.KeepAspectRatio).save(b, \"PNG\"); print(\"PNG\", base64.b64encode(bytes(b.data())).decode())'",
            timeout=90)
        for line in grab.splitlines():
            if line.startswith("PNG "):
                import base64
                (out / (firmware + "-x11.png")).write_bytes(base64.b64decode(line[4:]))
            else:
                print("%s: %s" % (firmware, line))
        (out / (firmware + "-journal.txt")).write_text(m.guest(
            "systemctl --no-pager status pr7tv.service plymouth-quit-wait.service 2>&1; "
            "journalctl -b --no-pager -u pr7tv.service 2>&1 | tail -n 150; "
            "tail -n 60 /var/log/Xorg.0.log /storage/.local/share/xorg/Xorg.0.log 2>&1"))
        # what failed on the first real box: names (github.com), the update check, SSH
        names = m.guest("getent hosts github.com || echo NO-NAMES")
        update = m.guest("cd /opt/pr7tv/current && PYTHONPATH=. ./venv/bin/python -m pr7tv.system.update check 2>&1; "
                         "echo EXIT=$?", timeout=300)
        try:
            with socket.create_connection(("127.0.0.1", SSH_PORT), timeout=10) as s:
                banner = s.recv(64).decode(errors="replace")
        except OSError as error:
            banner = str(error)
        (out / (firmware + "-checks.txt")).write_text("names: %s\nupdate: %s\nssh: %s\n" % (names, update, banner))
        log = m.log()
        m.stop()
        result("NO-NAMES" not in names and "github" in names, "%s: names are looked up (github.com)" % firmware.upper())
        result("EXIT=0" in update, "%s: the update check works (%s)" % (
            firmware.upper(), update.strip().splitlines()[-2] if update.strip().count("\n") else update.strip()))
        result(banner.startswith("SSH-"), "%s: SSH answers (%s)" % (firmware.upper(), banner.strip()[:40]))
        result(running, "%s: PR7-TV started on the installed box" % firmware.upper())
        result("PR7TV-STARTING Alpha" in log, "%s: the box is called Alpha" % firmware.upper())
        result(lit(shot) > 0.05, "%s: something on the screen (%.0f%% lit)" % (firmware.upper(), 100 * lit(shot)))
        result(in_colour(shot), "%s: the picture is in colour" % firmware.upper())
        result("PR7TV-ENDED" not in log, "%s: PR7-TV kept running" % firmware.upper())

    # 4. the stick, as a person starts it (UEFI, its own boot menu): the installer's first screen
    m = Machine(["-cdrom", str(iso), "-boot", "d"], work, "stick", uefi=True)
    m.wait_for("never", 150, frames=out / "boot", every=10)       # the menu's 5 s, then the stick's system
    shot = m.screenshot(out / "stick.png")
    m.stop()
    result(lit(shot) > 0.01, "the stick starts to the installer (%.0f%% lit)" % (100 * lit(shot)))

    for name in os.listdir(work):
        if name.endswith("-serial.log"):
            shutil.copy(work / name, out / name)
    shutil.rmtree(work, ignore_errors=True)
    (out / "result.txt").write_text("\n".join(results) + "\n")
    print("\n".join(results))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
