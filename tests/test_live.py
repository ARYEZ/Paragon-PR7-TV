"""The standalone image's build files (live/): what CI's ISO build and boot test can't afford to find out late."""

import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = os.path.join(ROOT, "live")
INCLUDES = os.path.join(LIVE, "config", "includes.chroot")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as handle:
        return handle.read()


def test_the_scripts_are_executable_and_parse():
    scripts = [os.path.join(LIVE, "build.sh"), os.path.join(LIVE, "auto", "config")]
    hooks = os.path.join(LIVE, "config", "hooks", "normal")
    scripts += [os.path.join(hooks, name) for name in os.listdir(hooks)]
    scripts += [os.path.join(INCLUDES, "usr/libexec/pr7tv", name) for name in ("session", "xsession")]
    for script in scripts:
        assert os.access(script, os.X_OK), script
        shell = "bash" if read(script).startswith("#!/bin/bash") else "sh"
        assert subprocess.run([shell, "-n", script]).returncode == 0, script


def test_the_box_layout_matches_the_python_side():
    from pr7tv.system import DATA
    for script in ("session", "xsession"):
        assert "DATA=%s\n" % DATA in read(INCLUDES, "usr/libexec/pr7tv", script)
    assert "--restart-when \"$APP/next\"" in read(INCLUDES, "usr/libexec/pr7tv/xsession")
    from pr7tv.ui.app import RESTART_CODE
    assert '"$code" = %d' % RESTART_CODE in read(INCLUDES, "usr/libexec/pr7tv/xsession")


def test_the_services_and_their_files():
    service = read(INCLUDES, "etc/systemd/system/pr7tv.service")
    assert "ExecStart=/usr/libexec/pr7tv/session" in service and "Restart=always" in service
    enabled = re.search(r"^systemctl enable (.*)$", read(LIVE, "config/hooks/normal/0200-pr7tv-system.hook.chroot"), re.M)
    for unit in enabled.group(1).split():
        if unit.startswith("pr7tv"):
            assert os.path.exists(os.path.join(INCLUDES, "etc/systemd/system", unit)), unit
    assert "-m pr7tv.system.update check" in read(INCLUDES, "etc/systemd/system/pr7tv-update.service")


def test_the_package_list():
    packages = [line.strip() for line in read(LIVE, "config/package-lists/pr7tv.list.chroot").splitlines()
                if line.strip() and not line.startswith("#")]
    assert len(packages) == len(set(packages))
    # what the installer, the setup and the player run
    for needed in ("sshpass", "whiptail", "gdisk", "squashfs-tools", "dosfstools", "grub-pc-bin", "grub-efi-amd64-bin",
                   "nfs-common", "libmpv2", "xinit", "xserver-xorg-core", "python3-venv", "plymouth", "openssh-server"):
        assert needed in packages, needed
    assert not any("plasma" in p or p.startswith("kde") for p in packages)        # nothing from the desktop


def test_names_can_be_looked_up():
    assert "stub-resolv.conf" in read(INCLUDES, "etc/tmpfiles.d/pr7tv-resolv.conf")
    assert "FallbackDNS=" in read(INCLUDES, "etc/systemd/resolved.conf.d/pr7tv.conf")
    assert "systemd-resolved" in read(LIVE, "config/package-lists/pr7tv.list.chroot")


def test_the_splash():
    theme = read(INCLUDES, "usr/share/plymouth/themes/pr7tv/pr7tv.plymouth")
    assert "ModuleName=script" in theme
    assert '"LOADING BG.png"' in read(LIVE, "build.sh").replace("/work/pr7tv/ui/media/", "")
    assert os.path.exists(os.path.join(ROOT, "pr7tv", "ui", "media", "LOADING BG.png"))
    assert "plymouth-set-default-theme pr7tv" in read(LIVE, "config/hooks/normal/0200-pr7tv-system.hook.chroot")
