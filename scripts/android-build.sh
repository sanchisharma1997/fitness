#!/usr/bin/env bash
# Builds the Android app on this Windows computer (Git Bash). Node 24 runs in Docker; Gradle uses Android Studio's Java.
#   scripts/android-build.sh test      a debug APK that opens a copy of the app on this computer
#                                      (http://localhost:8093, reached from the phone with `adb reverse`)
#   scripts/android-build.sh debug     a debug APK that opens the live site
#   scripts/android-build.sh release   the signed bundle (.aab) to upload to Google Play
set -euo pipefail
kind=${1:-debug}
here=$(cd "$(dirname "$0")/.." && pwd)
web="$here/frontend"
export JAVA_HOME=${JAVA_HOME:-"/c/Program Files/Android/Android Studio/jbr"}
export ANDROID_HOME=${ANDROID_HOME:-"$LOCALAPPDATA/Android/Sdk"}
server=""
[ "$kind" = test ] && server=http://localhost:8093

MSYS_NO_PATHCONV=1 docker run --rm -v "$(cd "$web" && pwd -W):/web" -w /web -e APP_SERVER="$server" node:24-alpine \
  sh -c "npm install --no-audit --no-fund --loglevel=error && npx cap sync android"

config="$web/android/app/src/main/assets/capacitor.config.json"
if [ "$kind" = release ]; then
  grep -q '"url": "https://fitness-410166582326.europe-west1.run.app"' "$config" || { echo "The app doesn't point at the live site"; exit 1; }
  grep -q '"cleartext": true' "$config" && { echo "A release must not allow plain http"; exit 1; }
  [ -f "$web/android/app/google-services.json" ] || { echo "Put google-services.json from Firebase in frontend/android/app/ first"; exit 1; }
  [ -f "${FS_KEYSTORE_PROPERTIES:-$HOME/fitness-squad-keys/keystore.properties}" ] || { echo "No upload key: run scripts/android-make-key.ps1"; exit 1; }
fi

if [ "$kind" = test ]; then  # the offline page's button must not take a test build to the live site
  sed -i "s#https://fitness-410166582326.europe-west1.run.app/#$server/#" "$web/android/app/src/main/assets/public/offline.html"
fi

cd "$web/android"
if [ "$kind" = release ]; then
  ./gradlew -q bundleRelease
  echo "Upload this to Google Play: $web/android/app/build/outputs/bundle/release/app-release.aab"
else
  ./gradlew -q assembleDebug
  if [ "$kind" = test ]; then  # a test build lets the app use plain http: put the project back the way it's committed
    MSYS_NO_PATHCONV=1 docker run --rm -v "$(cd "$web" && pwd -W):/web" -w /web node:24-alpine sh -c "npx cap sync android >/dev/null"
  fi
  echo "Install with: adb install -r $web/android/app/build/outputs/apk/debug/app-debug.apk"
fi
