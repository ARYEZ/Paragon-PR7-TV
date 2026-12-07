#!/bin/bash
# Bring Paragon Home (ARYEZ/script.paragon.home) into PR7-TV at a given commit, unchanged:
#
#   tools/vendor_paragon_home.sh /path/to/script.paragon.home [COMMIT]
#
# The add-on goes to pr7tv/paragonhome/addon (its tests and tools left out) and the commit to
# pr7tv/paragonhome/PIN. PR7-TV runs it with stand-ins for Kodi's modules (pr7tv/paragonhome/kodi.py).
set -euo pipefail
src=$1
commit=${2:-$(git -C "$src" rev-parse HEAD)}
here=$(cd "$(dirname "$0")/.." && pwd)
dest=$here/pr7tv/paragonhome/addon
rm -rf "$dest"
mkdir -p "$dest"
git -C "$src" archive "$commit" | tar -x -C "$dest" --exclude=tests --exclude=tools --exclude=.github \
    --exclude=CLAUDE.md --exclude=HANDOFF.md
echo "$commit" > "$here/pr7tv/paragonhome/PIN"
echo "Paragon Home $(grep -o 'version="[^"]*"' "$dest/addon.xml" | sed -n 2p) at $commit"
