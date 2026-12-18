#!/bin/sh
# Local development build. Use the matching, already installed Freefall 0.3.0
# Python runtime as a donor. Never modify the donor or an existing build.
set -eu
cd "$(dirname "$0")/.."
donor=${1:-/Applications/Freefall.app}
out="app/build/Freefall Basejump.app"
[ ! -e "$out" ] || { echo "Move the previous build out of $out first" >&2; exit 1; }
read_info() { /usr/libexec/PlistBuddy -c "Print :$1" "$donor/Contents/Info.plist"; }
[ "$(read_info CFBundleIdentifier)" = ai.freefall.app ]
[ "$(read_info CFBundleShortVersionString)" = 0.3.0 ]
codesign --verify --strict "$donor"
swift build --package-path app --build-system native -c release --product FreefallApp
mkdir -p app/build
stage=$(mktemp -d app/build/.basejump.XXXXXX)
trap 'rm -rf "$stage"' EXIT
app="$stage/Freefall Basejump.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp app/.build/release/FreefallApp "$app/Contents/MacOS/Freefall Basejump"
cp app/Resources/Freefall-Info.plist "$app/Contents/Info.plist"
for key in CFBundleName CFBundleDisplayName CFBundleExecutable; do
    plutil -replace "$key" -string "Freefall Basejump" "$app/Contents/Info.plist"
done
plutil -replace CFBundleIdentifier -string io.github.gindinconsulting.freefall.basejump "$app/Contents/Info.plist"
cp app/Resources/AppIcon.icns src/freefall/model_picks.json "$app/Contents/Resources/"
printf 'APPL????' > "$app/Contents/PkgInfo"
brain="$app/Contents/Resources/brain"
ditto "$donor/Contents/Resources/brain" "$brain"
pkg="$brain/python/lib/python3.13/site-packages/freefall"
[ -f "$pkg/__init__.py" ] && [ ! -L "$pkg" ] || exit 1
# Only replace the module inside the staging directory. No bytecode from either tree.
mv "$pkg" "$stage/stock-module"
mkdir "$pkg"
rsync -a --exclude=__pycache__ --exclude='*.pyc' src/freefall/ "$pkg/"
"$brain/python/bin/python3" -IB -c 'import freefall.brain.search, freefall.server, sys; assert freefall.brain.search.__file__.startswith(sys.prefix)'
codesign --force --options runtime --entitlements app/Resources/Freefall.entitlements --sign - "$app"
codesign --verify --strict "$app"
mv "$app" "$out"
printf 'Local preview ready at %s\n' "$out"
