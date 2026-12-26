#!/usr/bin/env bash
# Builds release/StephanianKoinonia-<version>-<arch>.dmg from "dist/Stephanian Koinonia.app".
set -euo pipefail
VERSION="${1:-0.1.0}"
ARCH="$(uname -m)"
APP="dist/Stephanian Koinonia.app"
[ -d "$APP" ] || { echo "Build the app first: pyinstaller packaging/koinonia.spec"; exit 1; }
# Ad-hoc signature so the bundle (including the Chromium helper) runs on Apple Silicon.
# This is NOT a Developer ID signature; see docs/RELEASE.md for signing and notarisation.
codesign --force --deep --sign - "$APP"
STAGE="$(mktemp -d)"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
mkdir -p release
hdiutil create -volname "Stephanian Koinonia" -srcfolder "$STAGE" -ov -format UDZO \
  "release/StephanianKoinonia-${VERSION}-${ARCH}.dmg"
rm -rf "$STAGE"
echo "release/StephanianKoinonia-${VERSION}-${ARCH}.dmg"
