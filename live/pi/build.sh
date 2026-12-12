#!/bin/bash
# Build Paragon PR7-TV's Raspberry Pi image (Pi 5, and Pi 4): a card image for Raspberry Pi Imager or balenaEtcher.
# Runs as root in a 64-bit ARM Debian 13 container (CI: an ARM runner,
#   docker run --rm --privileged -v "$PWD:/work" debian:trixie bash /work/live/pi/build.sh)
# Debian 13 for ARM (debootstrap) with Raspberry Pi's kernels and boot firmware (archive.raspberrypi.com), the PC
# image's packages less its PC-only ones, its files (live/config/includes.chroot) and its two setup hooks, so the
# Pi is the same box: root's home /storage, SSH, PR7-TV at boot, the first setup copying from another box, the
# nightly updates. The card: a FAT boot partition (PR7BOOT) and the system (PR7TV), grown to fill the card at the
# first start. Out: live/pi/PR7-TV-<version>-pi.img.xz.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
[ "$(dpkg --print-architecture)" = arm64 ] || { echo "build on 64-bit ARM (an arm64 runner)"; exit 1; }
apt-get update
apt-get install -y --no-install-recommends debootstrap ca-certificates curl gpg dosfstools mtools e2fsprogs \
    fdisk xz-utils rsync python3

cd /work/live/pi
version=$(PYTHONPATH=/work python3 -c 'import pr7tv; print(pr7tv.__version__)')
root=/work/live/pi/rootfs
boot=$root/boot/firmware
umount -R "$root" 2>/dev/null || true
rm -rf "$root" ./*.img ./*.img.xz
mkdir -p "$root"

debootstrap --arch arm64 --variant=minbase --include=ca-certificates,gpg,apt-utils trixie "$root" http://deb.debian.org/debian/
mount -t proc proc "$root/proc"; mount -t sysfs sys "$root/sys"; mount --bind /dev "$root/dev"
mount -t devpts devpts "$root/dev/pts"
trap 'umount -R "$root/proc" "$root/sys" "$root/dev/pts" "$root/dev" 2>/dev/null || true' EXIT
# packages start no services in here
printf '#!/bin/sh\nexit 101\n' > "$root/usr/sbin/policy-rc.d"; chmod +x "$root/usr/sbin/policy-rc.d"

# Debian 13 and Raspberry Pi's archive (its kernels and firmware are newer than Debian's and win by version)
# (its keyring package's key: the older raspberrypi.gpg.key is bound with SHA-1, which Debian 13's apt refuses)
pool=https://archive.raspberrypi.com/debian/pool/main/r/raspberrypi-archive-keyring/
keyring=$(curl -fsSL "$pool" | grep -o 'raspberrypi-archive-keyring_[^"]*_all\.deb' | sort -uV | tail -1)
curl -fsSL -o /tmp/keyring.deb "$pool$keyring"
dpkg-deb -x /tmp/keyring.deb /tmp/keyring
ls -la /tmp/keyring/usr/share/keyrings/
key=$(ls /tmp/keyring/usr/share/keyrings/raspberrypi-archive-keyring.* | head -1)
case "$key" in
    *.gpg|*.pgp) cp "$key" "$root/usr/share/keyrings/raspberrypi-archive-keyring.pgp" ;;
    *) gpg --dearmor < "$key" > "$root/usr/share/keyrings/raspberrypi-archive-keyring.pgp" ;;
esac
cat > "$root/etc/apt/sources.list" <<SRC
deb http://deb.debian.org/debian trixie main contrib non-free non-free-firmware
deb http://deb.debian.org/debian trixie-updates main contrib non-free non-free-firmware
deb http://deb.debian.org/debian-security trixie-security main contrib non-free non-free-firmware
deb [signed-by=/usr/share/keyrings/raspberrypi-archive-keyring.pgp] http://archive.raspberrypi.com/debian trixie main
SRC
mkdir -p "$boot"
packages=$( (grep -v -x -F -f exclude.list ../config/package-lists/pr7tv.list.chroot; cat packages.list) \
            | sed 's/#.*//' | tr -s ' \n' '\n' | grep -v '^$')
chroot "$root" apt-get update
chroot "$root" apt-get install -y --no-install-recommends $packages

# the PC image's files and PR7-TV itself, then the same two setup hooks (Python environment; the box's system)
rsync -a ../config/includes.chroot/ "$root/"
release=$root/opt/pr7tv/releases/$version
mkdir -p "$release"
rsync -a --exclude __pycache__ /work/pr7tv /work/requirements.txt /work/LICENSE /work/NOTICE.md "$release/"
cp "/work/pr7tv/ui/media/LOADING BG.png" "$root/usr/share/plymouth/themes/pr7tv/loading.png"
cp files/99-pr7tv-vc4.conf "$root/etc/X11/xorg.conf.d/" 2>/dev/null || { mkdir -p "$root/etc/X11/xorg.conf.d"; cp files/99-pr7tv-vc4.conf "$root/etc/X11/xorg.conf.d/"; }
install -m 755 files/pr7tv-firstboot "$root/usr/libexec/pr7tv/firstboot"
cp files/pr7tv-firstboot.service "$root/etc/systemd/system/"
# names inside the chroot while the hooks fetch PR7-TV's Python packages (systemd-resolved's link has no resolver
# running in here; the system hook puts the link back)
cp --remove-destination /etc/resolv.conf "$root/etc/resolv.conf"
for hook in ../config/hooks/normal/*.hook.chroot; do
    echo "== $(basename "$hook")"
    chroot "$root" /bin/sh < "$hook"
done
chroot "$root" systemctl enable pr7tv-firstboot.service
touch "$root/etc/pr7tv-firstboot"
rm -f "$root"/etc/ssh/ssh_host_*

# the boot partition: the Pi's firmware, each kernel with its start-up files and device trees, the settings
cp -r "$root"/usr/lib/raspi-firmware/* "$boot/" 2>/dev/null || true
kernel_for() {   # kernel flavour -> the name the Pi's firmware loads
    local flavour=$1 name=$2 initrd=$3 v
    v=$(ls "$root"/boot/vmlinuz-*-"$flavour" | sort -V | tail -1)
    [ -n "$v" ] || { echo "no $flavour kernel"; exit 1; }
    cp "$v" "$boot/$name"
    cp "$root/boot/initrd.img-${v##*/vmlinuz-}" "$boot/$initrd"
    local modules=$root/usr/lib/linux-image-${v##*/vmlinuz-}
    # (where Raspberry Pi's packages keep them; their own kernel hook may have put them in place already)
    if [ -d "$modules/broadcom" ]; then cp "$modules"/broadcom/*.dtb "$boot/"; fi
    if [ -d "$modules/overlays" ]; then mkdir -p "$boot/overlays"; cp -r "$modules"/overlays/* "$boot/overlays/"; fi
}
kernel_for rpi-2712 kernel_2712.img initramfs_2712
kernel_for rpi-v8 kernel8.img initramfs8
cp files/config.txt "$boot/config.txt"
disk_id=$(printf '%08x' $(( (RANDOM << 16) ^ RANDOM ^ 0x50720000 )))
echo "console=tty1 root=PARTUUID=$disk_id-02 rootfstype=ext4 fsck.repair=yes rootwait quiet splash loglevel=3 vt.global_cursor_default=0 plymouth.ignore-serial-consoles" > "$boot/cmdline.txt"
cat > "$root/etc/fstab" <<FSTAB
PARTUUID=$disk_id-02  /              ext4  defaults,noatime  0  1
PARTUUID=$disk_id-01  /boot/firmware vfat  defaults          0  2
FSTAB
ls -la "$boot" | head -40

# what must be there for the box to start
for f in kernel_2712.img initramfs_2712 bcm2712-rpi-5-b.dtb kernel8.img bcm2711-rpi-4-b.dtb overlays/vc4-kms-v3d.dtbo; do
    [ -e "$boot/$f" ] || { echo "missing on the boot partition: $f"; exit 1; }
done

# out of the chroot
rm -f "$root/usr/sbin/policy-rc.d"
chroot "$root" apt-get clean
rm -rf "$root"/var/lib/apt/lists/* "$root"/tmp/* "$root"/root/.cache
: > "$root/etc/machine-id"
umount -R "$root/proc" "$root/sys" "$root/dev/pts" "$root/dev"
trap - EXIT

# the card image: 512 MiB boot (FAT32) from 4 MiB, then the system (ext4), made without loop devices
boot_mb=512
used_mb=$(du -sm --exclude=boot/firmware "$root" | cut -f1)
root_mb=$(( used_mb * 115 / 100 + 600 ))
image=PR7-TV-$version-pi.img
truncate -s $(( (4 + boot_mb + root_mb) * 1024 * 1024 )) "$image"
printf 'label: dos\nlabel-id: 0x%s\nstart=4MiB, size=%dMiB, type=c\nstart=%dMiB, type=83\n' \
    "$disk_id" "$boot_mb" $(( 4 + boot_mb )) | sfdisk "$image"
mkfs.vfat -F 32 -n PR7BOOT -C boot.part $(( boot_mb * 1024 ))
mcopy -s -i boot.part "$boot"/* ::/
rm -rf "$boot" && mkdir "$boot"                    # (it's the FAT partition's, mounted there)
mkfs.ext4 -q -L PR7TV -d "$root" -E root_owner=0:0 rootfs.part "${root_mb}M"
dd if=boot.part of="$image" bs=1M seek=4 conv=notrunc status=none
dd if=rootfs.part of="$image" bs=1M seek=$(( 4 + boot_mb )) conv=notrunc status=none
rm -f boot.part rootfs.part
sfdisk -d "$image"
xz -T0 -6 "$image"
ls -la ./*.img.xz
