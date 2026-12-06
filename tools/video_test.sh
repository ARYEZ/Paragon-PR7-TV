#!/bin/bash
# PR7-TV video test, for one box booted from a PR7-OS (or any Debian 13) live USB stick.
#
# In the live desktop, open a terminal and run:
#
#   curl -fsSL https://raw.githubusercontent.com/ARYEZ/Paragon-PR7-TV/main/tools/video_test.sh | bash
#
# It installs what the test needs into the live session (nothing on the box's
# own disk is touched), mounts the server's TELEVISION and MOVIES shares
# read-only, plays files from them with both engines full screen (about 10
# minutes; leave the box alone meanwhile) and writes ~/pr7tv-video-test.txt.
#
# Options go after "bash -s --", e.g. a 30-minute long run per engine:
#   curl -fsSL .../video_test.sh | bash -s -- --soak 30
#
# Settings (environment): PR7TV_SERVER (10.0.0.39), PR7TV_SHARES
# ("/mnt/user/TELEVISION /mnt/user/MOVIES"); PR7TV_MEDIA=folder to use a local
# folder instead of mounting; PR7TV_SKIP_APT=1 to skip installing packages.

# Plain sh only up to here: on a LibreELEC box "bash" is BusyBox's sh, which can't even read what follows.
if [ -z "${BASH_VERSION:-}" ] || ! command -v apt-get >/dev/null 2>&1; then
    echo "This is for the PR7-OS (or Debian 13) computer, not a LibreELEC box: run it in a terminal there,"
    echo "logged in as its admin account (on PR7-OS: aryez)."
    exit 1
fi

set -uo pipefail

SERVER=${PR7TV_SERVER:-10.0.0.39}
SHARES=${PR7TV_SHARES:-"/mnt/user/TELEVISION /mnt/user/MOVIES"}
RAW=https://raw.githubusercontent.com/ARYEZ/Paragon-PR7-TV/main/tools
WORK=$HOME/pr7tv-video-test
MOUNTS=()

say() { printf '\n== %s\n' "$*"; }
die() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }

cleanup() {
    for m in "${MOUNTS[@]}"; do sudo umount "$m" 2>/dev/null || true; done
}
trap cleanup EXIT

[ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ] || die "run this in a terminal on the live desktop (it needs the screen)"
command -v apt-get >/dev/null || die "this needs a Debian-based live system (PR7-OS or Debian 13)"
mkdir -p "$WORK"

say "Checking this account may install and mount (your password may be asked; on a live stick it's \"live\")"
sudo -v || die "this account ($USER) isn't allowed to use sudo. Log in as the computer's admin account
(on PR7-OS: aryez, not aryez-remote) and run this again"

if [ -z "${PR7TV_SKIP_APT:-}" ]; then
    say "Installing what the test needs"
    sudo apt-get update -q || die "apt-get update failed (is the network up?)"
    for pkg in python3-venv python3-pip nfs-common libmpv2 vainfo pciutils curl \
               intel-media-va-driver i965-va-driver mesa-va-drivers \
               libegl1 libxkbcommon0 libxcb-cursor0 libpulse0; do
        sudo apt-get install -y -q --no-install-recommends "$pkg" >/dev/null 2>&1 \
            || echo "  (couldn't install $pkg; carrying on)"
    done
fi

MEDIA=()
if [ -n "${PR7TV_MEDIA:-}" ]; then
    MEDIA=("$PR7TV_MEDIA")
else
    say "Mounting the shares from $SERVER, read-only"
    for share in $SHARES; do
        target=/mnt/pr7tv/$(basename "$share")
        sudo mkdir -p "$target"
        if sudo mount -t nfs -o ro,soft,timeo=150,retrans=3 "$SERVER:$share" "$target" 2>/dev/null \
           || sudo mount -t nfs -o ro,soft,timeo=150,retrans=3,vers=3 "$SERVER:$share" "$target"; then
            MOUNTS+=("$target")
            MEDIA+=("$target")
            echo "  $SERVER:$share -> $target"
        else
            echo "  couldn't mount $SERVER:$share; leaving it out"
        fi
    done
fi
[ ${#MEDIA[@]} -gt 0 ] || die "no media to test with"

say "Setting up Python (PySide6 for Qt Multimedia, python-mpv for mpv)"
if [ ! -x "$WORK/venv/bin/python" ]; then
    python3 -m venv "$WORK/venv" || die "couldn't make a Python environment (python3-venv missing?)"
fi
"$WORK/venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1
"$WORK/venv/bin/pip" install -q PySide6 mpv || die "couldn't install PySide6 / mpv from PyPI"

HERE=$(cd "$(dirname "${BASH_SOURCE[0]:-.}")" 2>/dev/null && pwd || echo .)
if [ -f "$HERE/video_test.py" ]; then
    cp "$HERE/video_test.py" "$WORK/video_test.py"
else
    curl -fsSL "$RAW/video_test.py" -o "$WORK/video_test.py" || die "couldn't download video_test.py"
fi

say "Testing. The screen will show the videos full screen; please leave the box alone until it's done."
"$WORK/venv/bin/python" "$WORK/video_test.py" --media "${MEDIA[@]}" --out "$HOME/pr7tv-video-test.txt" "$@"
status=$?

say "Done. Please send $HOME/pr7tv-video-test.txt"
echo "(From the live desktop: open claude.ai in the browser and attach the file, or copy it to a USB stick.)"
exit $status
