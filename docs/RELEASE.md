# Building and releasing

## Development

```sh
pip install -r requirements-dev.txt
python -m app                         # run the desktop app (data in the per-user folder)
python -m app --data-dir ./scratch    # use a separate data folder
python -m app --self-test out         # generate + check a synthetic newsletter offline
QT_QPA_PLATFORM=offscreen python -m unittest discover -s . -p "test_*.py" -t .
```

Linux needs QtWebEngine's system libraries (see `.github/workflows/desktop.yml`).

## Building installers

Builds must run on the target operating system; CI does this on every push
(`.github/workflows/desktop.yml`) and uploads the installers as artifacts.

**Windows** (on Windows, Python 3.12, Inno Setup 6):
```bat
pip install -r requirements-dev.txt
pyinstaller packaging\koinonia.spec --noconfirm
dist\StephanianKoinonia\StephanianKoinonia.exe --self-test selftest
"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" /DAppVersion=0.1.0 packaging\windows\installer.iss
```
Result: `release\StephanianKoinonia-Setup-0.1.0.exe` (per-user install, no administrator rights).

**macOS** (on the Mac architecture you are building for):
```sh
pip install -r requirements-dev.txt
pyinstaller packaging/koinonia.spec --noconfirm
packaging/macos/build_dmg.sh 0.1.0
```
Result: `release/StephanianKoinonia-0.1.0-arm64.dmg` (or `-x86_64`).

## Code signing and notarisation — outstanding

The builds are **not** signed for public distribution yet:

* **Windows:** the installer and executable are unsigned. SmartScreen will warn
  ("Windows protected your PC" → More info → Run anyway). To remove the warning,
  sign `StephanianKoinonia.exe` and the installer with an Authenticode code
  signing certificate (OV/EV, or Azure Trusted Signing) using `signtool sign
  /fd sha256 /tr <timestamp-url> /td sha256 ...`, then rebuild the installer.
* **macOS:** the app has only an *ad-hoc* signature (enough to run on Apple
  Silicon). Gatekeeper will block it on first open (Control-click → Open, or
  System Settings → Privacy & Security → Open Anyway). For distribution:
  1. Apple Developer Program membership and a *Developer ID Application* certificate.
  2. Sign with hardened runtime: `codesign --deep --force --options runtime
     --entitlements entitlements.plist --sign "Developer ID Application: …"`.
     QtWebEngine needs `com.apple.security.cs.allow-jit` and
     `com.apple.security.cs.allow-unsigned-executable-memory` entitlements.
  3. Notarise and staple: `xcrun notarytool submit … --wait` then
     `xcrun stapler staple` on the app/DMG.

Until signing is done, the release candidates are suitable for testing on the
parish computers, not for unrestricted public distribution.
