#!/bin/bash
# Try PR7-TV on a PR7-OS (or Debian 13) computer: a Paragon TV box's channels, playing from the server.
#
# Log in as the computer's admin account (on PR7-OS: aryez), open a terminal and run:
#
#   curl -fsSL https://raw.githubusercontent.com/ARYEZ/Paragon-PR7-TV/main/tools/try_pr7tv.sh | PR7TV_BOX=10.0.0.X bash
#
# with PR7TV_BOX set to one of the boxes (a name or an address). The first time,
# it copies that box's Paragon TV data folder, channel logos and the skin's font over SSH (the
# box's root password is asked: LibreELEC's is "libreelec" unless it was
# changed) into ~/pr7tv/data. The box itself isn't changed. Later runs use the
# copy and don't need PR7TV_BOX; set it again to take a fresh copy.
#
# It installs what PR7-TV needs (packages, a Python environment in ~/pr7tv),
# mounts the server's shares read-only while it runs, and starts PR7-TV full
# screen. The day plan is off for a try-out (no shutdowns or rebuilds).
#
# Keys: up / down channels, numbers, Enter, I info, C / M / S sidebar (guide,
# speed dial...), P pause, Esc off, Q quit. Options for PR7-TV go after "bash -s --", e.g. --windowed.

# Plain sh only up to here: on a LibreELEC box "bash" is BusyBox's sh, which can't even read what follows.
if [ -z "${BASH_VERSION:-}" ] || ! command -v apt-get >/dev/null 2>&1; then
    echo "This is for the PR7-OS (or Debian 13) computer, not a LibreELEC box: run it in a terminal there,"
    echo "logged in as its admin account (on PR7-OS: aryez)."
    exit 1
fi

set -uo pipefail

say() { printf '\n== %s\n' "$*"; }
die() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }

# All in one function, read in full before anything runs: piped into bash, a command that reads its
# input (ssh, apt) could otherwise eat the rest of this script.
main() {
BOX=${PR7TV_BOX:-}
WORK=$HOME/pr7tv
DATA=${PR7TV_DATA:-$WORK/data}
APP=$WORK/app
CODE=https://codeload.github.com/ARYEZ/Paragon-PR7-TV/tar.gz/refs/heads/main
MOUNTS=()


trap 'for m in "${MOUNTS[@]}"; do sudo umount "$m" 2>/dev/null || true; done' EXIT

[ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ] || die "run this in a terminal on the desktop (it needs the screen)"
command -v apt-get >/dev/null || die "this needs a Debian-based system (PR7-OS or Debian 13)"
mkdir -p "$WORK"
# Work from the home folder: the data folder is replaced below, and a terminal sitting in it would be
# left in a folder that's gone (pip then fails with "No such file or directory").
cd "$HOME" || die "can't go to $HOME"

say "Checking this account may install and mount (your password may be asked)"
sudo -v || die "this account ($USER) isn't allowed to use sudo. Log in as the computer's admin account
(on PR7-OS: aryez, not aryez-remote) and run this again"

if [ -z "${PR7TV_SKIP_APT:-}" ]; then
    say "Installing what PR7-TV needs"
    sudo apt-get update -q || die "apt-get update failed (is the network up?)"
    for pkg in python3-venv python3-pip nfs-common libmpv2 openssh-client curl \
               intel-media-va-driver i965-va-driver mesa-va-drivers \
               libegl1 libxkbcommon0 libxcb-cursor0 libpulse0; do
        sudo apt-get install -y -q --no-install-recommends "$pkg" >/dev/null 2>&1 \
            || echo "  (couldn't install $pkg; carrying on)"
    done
fi

if [ -n "$BOX" ]; then
    say "Copying Paragon TV's data and logos from $BOX (its root password may be asked)"
    rm -rf "$DATA.new"
    mkdir -p "$DATA.new"
    # One SSH connection for all three copies, so the box's password is asked once.
    SSH_OPTS=(-o StrictHostKeyChecking=accept-new -o ControlMaster=auto -o ControlPersist=60
              -o "ControlPath=$WORK/.ssh-%r@%h:%p")
    scp -q -r "${SSH_OPTS[@]}" \
        "root@$BOX:/storage/.kodi/userdata/addon_data/script.paragontv/." "$DATA.new/" \
        || die "couldn't copy from $BOX (is SSH on? LibreELEC settings > Services > SSH)"
    scp -q -r "${SSH_OPTS[@]}" "root@$BOX:/storage/.kodi/addons/script.paragontv/resources/logos/." "$DATA.new/logos/" 2>/dev/null \
        || mkdir -p "$DATA.new/logos"
    # The Paragon skin's Bebas Neue, which the boxes draw with (its licence keeps it out of PR7-TV's code).
    mkdir -p "$DATA.new/fonts"
    scp -q "${SSH_OPTS[@]}" "root@$BOX:/storage/.kodi/addons/skin.paragon/fonts/BebasNeue.ttf" "$DATA.new/fonts/" 2>/dev/null \
        || echo "  (no skin.paragon font on $BOX; PR7-TV's own Bebas Neue will do)"
    # The skin's genre pictures (On Demand's file browser shows the playing show's): 58 MB, also kept out.
    mkdir -p "$DATA.new/skin/flags"
    scp -q -r "${SSH_OPTS[@]}" "root@$BOX:/storage/.kodi/addons/skin.paragon/media/flags/genre" "$DATA.new/skin/flags/" 2>/dev/null \
        || echo "  (no skin.paragon genre pictures on $BOX; the file browser shows the Paragon picture)"
    # The library read from the shares last time: the shares haven't changed, so no need to read it again.
    [ -f "$DATA/library.json" ] && cp "$DATA/library.json" "$DATA.new/"
    rm -rf "$DATA"
    mv "$DATA.new" "$DATA"
fi
[ -f "$DATA/settings2.xml" ] || die "no Paragon TV data in $DATA yet: run it again with PR7TV_BOX set to a box, e.g.
  curl -fsSL https://raw.githubusercontent.com/ARYEZ/Paragon-PR7-TV/main/tools/try_pr7tv.sh | PR7TV_BOX=10.0.0.X bash"

say "Getting the latest PR7-TV"
rm -rf "$APP.new"
mkdir -p "$APP.new"
curl -fsSL "$CODE" | tar -xz -C "$APP.new" --strip-components=1 || die "couldn't download PR7-TV"
rm -rf "$APP"
mv "$APP.new" "$APP"

say "Setting up Python (PySide6, mpv, mutagen)"
if [ ! -x "$WORK/venv/bin/python" ]; then
    python3 -m venv "$WORK/venv" || die "couldn't make a Python environment (python3-venv missing?)"
fi
"$WORK/venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1
"$WORK/venv/bin/pip" install -q -r "$APP/requirements.txt" || die "couldn't install PR7-TV's Python packages"

say "Finding the shares the channels play from"
mapfile -t SHARES < <("$WORK/venv/bin/python" "$APP/tools/try_setup.py" "$DATA") \
    || die "couldn't read the channels in $DATA"
for line in "${SHARES[@]}"; do
    source=${line% *}
    target=${line#* }
    sudo mkdir -p "$target"
    if mountpoint -q "$target"; then
        echo "  $target (already mounted)"
    elif sudo mount -t nfs -o ro,soft,timeo=150,retrans=3 "$source" "$target" 2>/dev/null \
         || sudo mount -t nfs -o ro,soft,timeo=150,retrans=3,vers=3 "$source" "$target"; then
        MOUNTS+=("$target")
        echo "  $source -> $target"
    else
        echo "  couldn't mount $source; its items will be skipped"
    fi
done

say "Starting PR7-TV (Q quits)"
# The day plan stays off for a try-out unless PR7TV_SCHEDULE=1 (then today's preset runs here: shutdowns,
# maintenance reading the library, the rebuild, startups; on this computer's copy only).
SCHEDULE=(--no-schedule)
[ "${PR7TV_SCHEDULE:-}" = "1" ] && SCHEDULE=()
cd "$APP" && "$WORK/venv/bin/python" -m pr7tv --data "$DATA" "${SCHEDULE[@]}" "$@"
}

main "$@"
