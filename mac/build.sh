#!/bin/bash
# Builds "Lecture Miner.app" and the disk image. Run on a Mac with Apple's command line tools: bash mac/build.sh
set -euo pipefail
cd "$(dirname "$0")/.."
V=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' app/miner/__init__.py)
OUT=mac/out; A="$OUT/disk/Lecture Miner.app"; DMG="Lecture-Miner-$V-Mac.dmg"
rm -rf "$OUT" "$DMG"; mkdir -p "$A/Contents/MacOS" "$A/Contents/Resources"
swiftc -O -swift-version 5 -target arm64-apple-macos15.0 mac/main.swift -o "$A/Contents/MacOS/Lecture Miner"
rsync -a --exclude __pycache__ --exclude '*.cmd' --exclude 'Self-test result.txt' app/ "$A/Contents/Resources/app/"
cp mac/icon.icns "$A/Contents/Resources/icon.icns"
cat > "$A/Contents/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Lecture Miner</string>
<key>CFBundleExecutable</key><string>Lecture Miner</string>
<key>CFBundleIdentifier</key><string>io.github.drpiyushent.lecture-miner</string>
<key>CFBundleIconFile</key><string>icon</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>$V</string>
<key>CFBundleVersion</key><string>$V</string>
<key>LSMinimumSystemVersion</key><string>15.0</string>
<key>LSApplicationCategoryType</key><string>public.app-category.education</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSHumanReadableCopyright</key><string>Copyright (C) 2026 Dr Piyush. GNU GPL v3. A study aid, not a medical device.</string>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
P
plutil -lint "$A/Contents/Info.plist"
# "-" is a seal without an Apple developer identity: it proves the app is intact, not who made it.
codesign --force --sign - "$A"
codesign --verify --deep --strict --verbose=2 "$A"
ln -s /Applications "$OUT/disk/Applications"
cp "mac/Read me first.txt" "$OUT/disk/"
for i in 1 2 3 4 5; do hdiutil create -volname "Lecture Miner" -srcfolder "$OUT/disk" -fs HFS+ -format UDZO -ov "$DMG" && break; sleep 5; done
hdiutil verify "$DMG"
shasum -a 256 "$DMG" | tee SHA256-Mac.txt
