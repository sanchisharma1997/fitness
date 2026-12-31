#!/usr/bin/env bash
# Runs this checkout on http://localhost:8093 for a test build of the app (scripts/android-build.sh test).
# Its own empty Postgres; Google sign-in works with the live client ID. Only ADMIN_EMAILS can get in at first.
#   ADMIN_EMAILS=you@gmail.com scripts/android-local.sh      (DEV_LOGIN=1 adds the test sign-in, only ever here)
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
py=$(command -v python || command -v python3)
config=$(curl -s https://fitness-410166582326.europe-west1.run.app/api/config)
client_id() { echo "$config" | "$py" -c 'import json,sys;print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
docker build -q -t fitness:android "$here" >/dev/null
docker network create fitness-android-net >/dev/null 2>&1 || true
docker inspect fitness-android-localdb >/dev/null 2>&1 || {
  docker run -d --name fitness-android-localdb --network fitness-android-net \
    -e POSTGRES_USER=fs -e POSTGRES_PASSWORD=fs -e POSTGRES_DB=fs postgres:16-alpine >/dev/null
  sleep 6
}
docker start fitness-android-localdb >/dev/null  # it stops when the computer restarts
docker rm -f fitness-android-app >/dev/null 2>&1 || true
docker run -d --name fitness-android-app --network fitness-android-net -p 8093:8080 \
  -e DATABASE_URL=postgresql+psycopg://fs:fs@fitness-android-localdb:5432/fs \
  -e GOOGLE_CLIENT_ID="$(client_id google_client_id)" -e GOOGLE_IOS_CLIENT_ID="$(client_id google_ios_client_id)" \
  -e ADMIN_EMAILS="${ADMIN_EMAILS:?say who may sign in}" -e SECRET_KEY="local-android-test-$(hostname)-0123456789abcdef" \
  -e APP_URL=http://localhost:8093 ${DEV_LOGIN:+-e DEV_LOGIN=1} ${FCM_PROJECT_ID:+-e FCM_PROJECT_ID="$FCM_PROJECT_ID"} \
  ${ADC:+-v "$ADC:/adc.json:ro" -e GOOGLE_APPLICATION_CREDENTIALS=/adc.json} fitness:android >/dev/null
for _ in $(seq 30); do curl -fs localhost:8093/api/health >/dev/null && break; sleep 1; done
echo "Running on http://localhost:8093. For a phone on USB: adb reverse tcp:8093 tcp:8093"
