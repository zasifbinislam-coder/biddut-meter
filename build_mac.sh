#!/bin/sh
# Builds "dist/Biddut Meter.app" and a DMG in dist_installer/.
# Needs: pip install psutil customtkinter pillow pyinstaller
set -eu
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"
VERSION=$("$PYTHON" -c 'from branding import APP_VERSION; print(APP_VERSION)')
DMG="dist_installer/BiddutMeter-$VERSION-$(uname -m).dmg"

"$PYTHON" -m PyInstaller BiddutMeter-mac.spec --noconfirm --clean

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
cp -R "dist/Biddut Meter.app" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
mkdir -p dist_installer
hdiutil create -volname "Biddut Meter" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
echo "Built $DMG"
