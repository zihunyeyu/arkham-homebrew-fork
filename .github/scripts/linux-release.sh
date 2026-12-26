#!/usr/bin/env bash
set -euo pipefail
base="arkham-card-maker-${VERSION}"
app="Arkham Card Maker"
tar -C dist -czf "artifacts/$base-linux-ubuntu$1.tar.gz" "$app"
tar -tzf "artifacts/$base-linux-ubuntu$1.tar.gz" > "$RUNNER_TEMP/archive-list"
grep -Fx "$app/$app" "$RUNNER_TEMP/archive-list"
mkdir -p package/opt package/usr/share/applications
cp -a "dist/$app" package/opt/arkham-card-maker
cp favicon.png package/opt/arkham-card-maker/
install -m 644 arkham-card-maker.desktop package/usr/share/applications/
if [[ "$1" = 24.04 ]]; then
    mkdir -p package/DEBIAN
    cat > package/DEBIAN/control <<'DEB'
Package: arkham-card-maker
Version: 3.5.3+studio.1
Section: graphics
Priority: optional
Architecture: amd64
Maintainer: Arkham Card Maker Studio <zihunyeyu@users.noreply.github.com>
Depends: libc6, libgl1, libnss3, libxkbcommon-x11-0, libxcb-cursor0, libasound2t64, libx11-xcb1, libdbus-1-3, libxcomposite1, libxdamage1, libxrandr2, libxtst6, libxfixes3, libdrm2, libgbm1, libatk-bridge2.0-0t64
Description: Arkham Card Maker Studio
 Desktop editor for custom cards.
DEB
    dpkg-deb --root-owner-group -Zzstd -z4 -b package "artifacts/$base-debian.deb"
    dpkg-deb -I "artifacts/$base-debian.deb"
else
    mkdir -p rpm/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}
    cat > rpm/SPECS/cardmaker.spec <<'RPM'
%global __os_install_post %{nil}
%global _build_id_links none
Name: arkham-card-maker
Version: 3.5.3
Release: 1.studio
Summary: Arkham Card Maker Studio
License: MIT
AutoReqProv: no
Requires: glibc, nss, mesa-libGL, libxkbcommon-x11, xcb-util-cursor, alsa-lib, libX11-xcb, libXcomposite, libXdamage, libXrandr, libXtst, libXfixes, libdrm, mesa-libgbm, dbus-libs, at-spi2-atk
%description
Desktop editor for custom cards.
%install
mkdir -p "%{buildroot}"
cp -a "%{payload}"/. "%{buildroot}/"
%files
/opt/arkham-card-maker
/usr/share/applications/arkham-card-maker.desktop
RPM
    rpmbuild --define "_topdir $PWD/rpm" --define "payload $PWD/package" --define "_binary_payload w4.gzdio" -bb rpm/SPECS/cardmaker.spec
    cp rpm/RPMS/x86_64/*.rpm "artifacts/$base-fedora.rpm"
    rpm -qpi "artifacts/$base-fedora.rpm"
fi
