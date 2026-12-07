#!/bin/bash
# Build the Paragon PR7-TV standalone image (an ISO that boots from a USB stick or DVD). Runs as root in a Debian 13
# container (CI: docker run --privileged debian:trixie) with the repository at /work:
#
#   docker run --rm --privileged -v "$PWD:/work" debian:trixie bash /work/live/build.sh
#
# PR7-TV's code goes in as /opt/pr7tv/releases/<version> (the layout the box's updates use: pr7tv.system.update),
# its Python environment is made inside the image (live/config/hooks/normal/0100-pr7tv.hook.chroot).
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends live-build debootstrap squashfs-tools xorriso mtools dosfstools \
    grub-common grub-efi-amd64-bin grub-pc-bin isolinux syslinux-common ca-certificates python3 python3-pil rsync cpio zstd xz-utils

version=$(PYTHONPATH=/work python3 -c 'import pr7tv; print(pr7tv.__version__)')
cd /work/live
lb clean --purge || true
rm -rf config/includes.chroot/opt config/bootloaders
./auto/config
release=config/includes.chroot/opt/pr7tv/releases/$version
mkdir -p "$release"
rsync -a --exclude __pycache__ /work/pr7tv /work/requirements.txt /work/LICENSE /work/NOTICE.md "$release/"
cp "/work/pr7tv/ui/media/LOADING BG.png" config/includes.chroot/usr/share/plymouth/themes/pr7tv/loading.png
# the stick's boot menu pictures (the binary hook puts them in place of live-build's Debian ones): Paragon TV's
# logo, cut from its loading screen, on black
mkdir -p /tmp/pr7tv-splash
python3 - <<'PY'
from PIL import Image
logo = Image.open("/work/pr7tv/ui/media/LOADING BG.png").convert("RGB").crop((1000, 392, 1830, 748))
for name, size, width in (("grub", (800, 600), 420), ("isolinux", (640, 480), 340)):
    picture = Image.new("RGB", size)
    small = logo.resize((width, round(logo.height * width / logo.width)), Image.LANCZOS)
    picture.paste(small, ((size[0] - small.width) // 2, size[1] // 20))
    picture.save("/tmp/pr7tv-splash/%s.png" % name)
PY
lb build 2>&1 | tee build.log
rm -f config/includes.chroot/usr/share/plymouth/themes/pr7tv/loading.png
ls -la ./*.iso
