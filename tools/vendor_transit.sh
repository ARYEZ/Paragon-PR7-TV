#!/bin/bash
# Bring Paragon Transit (Aryez/script.paragon.transit) into PR7-TV at a given commit, unchanged:
#
#   tools/vendor_transit.sh /path/to/script.paragon.transit [COMMIT]
#
# The add-on goes to pr7tv/transit/addon (its tests left out), the commit to pr7tv/transit/PIN and every file's
# sha256 to pr7tv/transit/MANIFEST (tests/test_transit.py checks the files still match it). PR7-TV runs it with
# stand-ins for Kodi's modules (pr7tv/transit/kodi.py), never by editing it.
set -euo pipefail
src=$1
commit=$(git -C "$src" rev-parse "${2:-HEAD}")
here=$(cd "$(dirname "$0")/.." && pwd)
dest=$here/pr7tv/transit/addon
rm -rf "$dest"
mkdir -p "$dest"
git -C "$src" archive "$commit" | tar -x -C "$dest" --exclude=tests --exclude=tools --exclude=.github \
    --exclude=.gitignore --exclude=CLAUDE.md --exclude=HANDOFF.md
echo "$commit" > "$here/pr7tv/transit/PIN"
(cd "$dest" && find . -type f | sed 's|^\./||' | LC_ALL=C sort | xargs -d '\n' sha256sum) > "$here/pr7tv/transit/MANIFEST"
echo "Paragon Transit $(grep -o 'version="[^"]*"' "$dest/addon.xml" | sed -n 2p) at $commit"
