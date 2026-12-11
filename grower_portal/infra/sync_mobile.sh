#!/usr/bin/env bash
# Rebuilds the web app and copies it into the Capacitor-wrapped
# Android/iOS projects (the native shells bundle the web build locally,
# they don't fetch it from CloudFront at runtime -- this is how any web
# code change gets into the native apps). Android can then be rebuilt
# with Gradle on this machine; iOS needs Xcode on a Mac.
#
# Usage: sync_mobile.sh [--build-android]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -W 2>/dev/null || pwd)"
FRONTEND_DIR="${SCRIPT_DIR}/../frontend"

echo "Building web app..."
( cd "${FRONTEND_DIR}" && npm run build )

echo "Syncing into android/ and ios/ projects..."
( cd "${FRONTEND_DIR}" && npx cap sync )

if [ "${1:-}" = "--build-android" ]; then
  echo "Building Android debug APK..."
  ( cd "${FRONTEND_DIR}/android" && ./gradlew.bat assembleDebug )
  echo "APK: ${FRONTEND_DIR}/android/app/build/outputs/apk/debug/app-debug.apk"
fi

echo "Done."
