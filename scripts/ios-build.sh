#!/usr/bin/env bash
# Builds the iPhone app for the iOS Simulator on a Mac with Xcode 27 and Node 24. Nothing is signed or uploaded:
# TestFlight builds are made by .github/workflows/ios.yml.
#   scripts/ios-build.sh test    opens a copy of the app on this computer (http://localhost:8093, see scripts/android-local.sh)
#   scripts/ios-build.sh debug   opens the live site
# GOOGLE_IOS_CLIENT_ID=... turns on Google sign-in. Without it the app says it isn't set up for iPhones yet.
set -euo pipefail
kind=${1:-debug}
web=$(cd "$(dirname "$0")/../frontend" && pwd)
server=""
[ "$kind" = test ] && server=http://localhost:8093
scheme=$(echo "${GOOGLE_IOS_CLIENT_ID:-not-set.apps.googleusercontent.com}" | tr . '\n' | tail -r | paste -sd . -) # the client ID, reversed

cd "$web"
[ -d node_modules/@capacitor/ios ] || npm install --no-audit --no-fund --no-package-lock --loglevel=error
APP_SERVER="$server" npx cap sync ios
if [ "$kind" = test ]; then # the offline page's button must not take a test build to the live site
  sed -i '' "s#https://fitness-410166582326.europe-west1.run.app/#$server/#" ios/App/App/public/offline.html
fi

out=${DERIVED_DATA:-$PWD/ios/App/build}
cd ios/App
xcodebuild -quiet -project App.xcodeproj -scheme App -configuration Debug -destination 'generic/platform=iOS Simulator' \
  -derivedDataPath "$out" ONLY_ACTIVE_ARCH=YES ARCHS="$(uname -m)" GOOGLE_IOS_URL_SCHEME="$scheme" build
app="$out/Build/Products/Debug-iphonesimulator/App.app"
if [ "$kind" = test ]; then (cd "$web" && npx cap sync ios >/dev/null); fi # put the project back on the live site
echo "Install on the open simulator:  xcrun simctl install booted '$app' && xcrun simctl launch booted com.fitnesssquad.app"
