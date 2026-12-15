#!/bin/bash
# Copyright (C) 2026 Roger Barthares
# SPDX-License-Identifier: GPL-3.0-only
# Build oyarsa-music-center_1.36_amd64.deb from this tree.
# The package carries mtp-mount and mtp-mountd and mounts every MTP player with
# them. It replaces both 1.35 packages: the gvfs build and the mtp-mount beta.
set -euo pipefail

V=1.36
PKG=oyarsa-music-center
ARCH=amd64
SRC=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
RELEASE_DIR=${OYARSA_RELEASE_DIR:-$SRC/release-$V}
OUT=$RELEASE_DIR
DOWNLOADS_DIR=${OYARSA_DOWNLOADS_DIR:-$HOME/Downloads/NMC}
STAGE=$(mktemp -d /tmp/deb-oyarsa-XXXXXX)
trap 'rm -rf "$STAGE"' EXIT
APPDIR=$STAGE/opt/$PKG

test -f "$SRC/oyarsa.py"
test -d "$SRC/assets/PySide6"
for tool in mtp-mount mtp-mountd; do
    test -x "$SRC/bin/$tool" || {
        echo "bin/$tool is missing. Build it first:" >&2
        echo "  cargo install mtp-mount --locked --root /tmp/mtp-build" >&2
        echo "  mkdir -p bin && cp /tmp/mtp-build/bin/mtp-mount /tmp/mtp-build/bin/mtp-mountd bin/" >&2
        exit 1
    }
done

mkdir -p "$APPDIR" "$STAGE/DEBIAN" \
         "$STAGE/usr/bin" \
         "$STAGE/usr/share/applications" \
         "$STAGE/usr/share/icons/hicolor/256x256/apps" \
         "$STAGE/usr/share/metainfo" \
         "$STAGE/usr/share/doc/$PKG" \
         "$STAGE/usr/lib/udev/rules.d"

# only what the app runs on: the script, the launcher, the icon, the docs, the
# bundled runtime and the two mtp-mount programs.
cp -a "$SRC/run.sh" "$SRC/oyarsa.py" "$SRC/oyarsa.png" "$SRC/sync-log.png" \
      "$SRC/README.md" "$SRC/THIRD_PARTY_LICENSES.md" "$SRC/requirements.txt" \
      "$SRC/bin" "$APPDIR/"
cp -a "$SRC/assets" "$APPDIR/assets"
find "$APPDIR" -name '__pycache__' -type d -prune -exec rm -rf {} +
find "$APPDIR" -name '*.pyc' -delete
printf '%s\n' "1.36" > "$APPDIR/BUNDLE_VERSION"

cat > "$STAGE/usr/bin/oyarsa-music-center" <<'LAUNCH'
#!/bin/sh
if [ -f /opt/oyarsa-music-center/run.sh ]; then
    exec /opt/oyarsa-music-center/run.sh "$@"
fi
exec "${OYARSA_CACHE:-$HOME/.cache/Oyarsa}/app/run.sh" "$@"
LAUNCH
chmod 0755 "$STAGE/usr/bin/oyarsa-music-center" "$APPDIR/run.sh" \
            "$APPDIR/bin/mtp-mount" "$APPDIR/bin/mtp-mountd"

cat > "$STAGE/usr/share/applications/$PKG.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Oyarsa Music Center
GenericName=Music Player
Comment=Music library, player, tagger and device sync
Exec=/usr/bin/oyarsa-music-center %U
TryExec=/usr/bin/oyarsa-music-center
Icon=$PKG
Terminal=false
Categories=AudioVideo;Audio;Player;Qt;
Keywords=music;audio;player;library;cd;sync;mp3;flac;
StartupNotify=true
DESKTOP

install -m 0644 "$SRC/oyarsa.png" "$STAGE/usr/share/icons/hicolor/256x256/apps/$PKG.png"
sed -e "s/@V@/$V/g" -e "s/@DATE@/$(date +%Y-%m-%d)/g" \
    "$SRC/packaging/io.github.maleld1l.OyarsaMusicCenter.metainfo.xml.in" \
    > "$STAGE/usr/share/metainfo/io.github.maleld1l.OyarsaMusicCenter.metainfo.xml"
install -m 0644 "$SRC/README.md" "$STAGE/usr/share/doc/$PKG/README.md"
install -m 0644 "$SRC/THIRD_PARTY_LICENSES.md" "$STAGE/usr/share/doc/$PKG/THIRD_PARTY_LICENSES.md"
install -m 0644 "$SRC/LICENSE" "$STAGE/usr/share/doc/$PKG/LICENSE"
install -m 0644 "$SRC/SOURCE_OFFER.md" "$STAGE/usr/share/doc/$PKG/SOURCE_OFFER.md"
install -m 0644 "$SRC/TRADEMARK.md" "$STAGE/usr/share/doc/$PKG/TRADEMARK.md"
install -m 0644 "$SRC/PROVENANCE.md" "$STAGE/usr/share/doc/$PKG/PROVENANCE.md"
mkdir -p "$STAGE/usr/share/doc/$PKG/LICENSES"
cp -a "$SRC/LICENSES/." "$STAGE/usr/share/doc/$PKG/LICENSES/"
install -m 0644 "$SRC/packaging/69-oyarsa-mtp.rules" \
    "$STAGE/usr/lib/udev/rules.d/69-oyarsa-mtp.rules"

cat > "$STAGE/usr/share/doc/$PKG/copyright" <<'COPY'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: oyarsa-music-center
Source: https://github.com/Maleld1l/Oyarsa-Music-Center

Files: *
Copyright: 2026 Roger Barthares
License: GPL-3.0-only
 This program is free software: you can redistribute it and/or modify it
 under the terms of the GNU General Public License as published by the Free
 Software Foundation, version 3 only.
 .
 On Debian systems the complete GPLv3 text is in
 /usr/share/common-licenses/GPL-3. The complete text is also installed as
 /usr/share/doc/oyarsa-music-center/LICENSE.

Files: bin/mtp-mount bin/mtp-mountd
Copyright: 2026 David Veszelovszki
License: MIT or Apache-2.0
 See LICENSES/MIT.txt and LICENSES/Apache-2.0.txt.

Files: assets/PySide6/* assets/shiboken6/*
Copyright: Qt Company and contributors
License: LGPL-3.0-only
 See LICENSES/LGPL-3.0.txt and THIRD_PARTY_LICENSES.md.

Files: assets/mutagen/*
Copyright: Mutagen contributors
License: GPL-2.0-or-later
 See LICENSES/GPL-2.0.txt and THIRD_PARTY_LICENSES.md.

Files: assets/fonts/*
Copyright: Bitstream, Inc. and DejaVu contributors
License: Bitstream-Vera
 See LICENSES/DejaVu.txt.

Files: sync-log.png
Copyright: Lucide Icons and contributors
License: ISC
 See LICENSES/Lucide.txt.

Files: oyarsa.png
Copyright: 2026 Roger Barthares
License: GPL-3.0-only
 The name and logo are subject to the trademark policy in TRADEMARK.md.
COPY

cat > "$STAGE/DEBIAN/postinst" <<'POSTINST'
#!/bin/sh
set -e
if command -v udevadm >/dev/null 2>&1; then
    udevadm control --reload-rules || true
    udevadm trigger --subsystem-match=usb --action=change || true
fi
exit 0
POSTINST
cat > "$STAGE/DEBIAN/postrm" <<'POSTRM'
#!/bin/sh
set -e
if command -v udevadm >/dev/null 2>&1; then
    udevadm control --reload-rules || true
fi
exit 0
POSTRM
chmod 0755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/postrm"

SIZE=$(du -sk "$STAGE" | cut -f1)
cat > "$STAGE/DEBIAN/control" <<CONTROL
Package: $PKG
Version: $V
Architecture: $ARCH
Maintainer: Roger Barthares <roger.barthares@gmail.com>
Installed-Size: $SIZE
Section: sound
Priority: optional
Homepage: https://github.com/Maleld1l/Oyarsa-Music-Center
Conflicts: ariance-music-center, ariance-music-center-mtp-mount-beta
Replaces: ariance-music-center, ariance-music-center-mtp-mount-beta
Description: Music library, player, tagger and device sync
 Oyarsa Music Center plays and tags a local music library, rips and burns
 audio CDs with buffering so the drive is not read during playback, and
 syncs to USB players, iPods and MTP phones.
 .
 MTP players are mounted with mtp-mount, which this package carries. The app
 keeps its settings in ~/Oyarsa and its cache in ~/.cache/Oyarsa.
CONTROL

DEPS="python3 (>= 3.9), libc6 (>= 2.34), libstdc++6, libgcc-s1, fuse3"
DEPS="$DEPS, libx11-6, libx11-xcb1, libxcb1, libxcb-glx0, libxcb-randr0"
DEPS="$DEPS, libxcb-render0, libxcb-shm0, libxcb-sync1, libxcb-xfixes0"
DEPS="$DEPS, libxcomposite1, libxcursor1, libxdamage1, libxfixes3, libxi6"
DEPS="$DEPS, libxinerama1, libxext6, libxrender1"
DEPS="$DEPS, libgl1, libegl1, libglvnd0, libglx0, libdrm2, libepoxy0"
DEPS="$DEPS, libdbus-1-3, libglib2.0-0, libfontconfig1, libfreetype6, libexpat1"
DEPS="$DEPS, zlib1g, libzstd1, libbz2-1.0, liblzma5, libpcre2-8-0, libsystemd0"
DEPS="$DEPS, libcap2, libgcrypt20, libgpg-error0, liblz4-1, libmd0, libbsd0"
DEPS="$DEPS, libgssapi-krb5-2, libkrb5-3, libk5crypto3, libkrb5support0"
DEPS="$DEPS, libkeyutils1, libcom-err2, libwayland-client0, libpulse0"
printf 'Depends: %s\n' "$DEPS" >> "$STAGE/DEBIAN/control"
printf 'Recommends: ffmpeg, cdparanoia, eject, genisoimage, wodim | cdrdao, libssl3 | libssl3t64\n' \
    >> "$STAGE/DEBIAN/control"

mkdir -p "$OUT" "$DOWNLOADS_DIR"
find "$STAGE" -type d -exec chmod 0755 {} +
find "$STAGE" -type f -exec chmod 0644 {} +
chmod 0755 "$STAGE/usr/bin/oyarsa-music-center" "$APPDIR/run.sh" \
            "$APPDIR/bin/mtp-mount" "$APPDIR/bin/mtp-mountd" \
            "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/postrm"
find "$STAGE" -type f -name '*.so*' -exec chmod 0644 {} +

dpkg-deb --root-owner-group -Zzstd -z19 --build "$STAGE" "$OUT/${PKG}_${V}_${ARCH}.deb"
cp -f "$OUT/${PKG}_${V}_${ARCH}.deb" "$DOWNLOADS_DIR/"
ls -lh "$OUT/${PKG}_${V}_${ARCH}.deb" "$DOWNLOADS_DIR/${PKG}_${V}_${ARCH}.deb"
