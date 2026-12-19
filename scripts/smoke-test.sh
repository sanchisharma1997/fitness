#!/usr/bin/env bash
# Checks an image against Postgres 16, the database production uses.
#   scripts/smoke-test.sh NEW_IMAGE [LIVE_IMAGE]
# With LIVE_IMAGE, the live version creates the tables first and the new version starts on
# top of them, so a missing database change is caught here instead of in production.
set -euo pipefail

new=$1
live=${2:-}
here=$(cd "$(dirname "$0")" && pwd)
name=fitness-smoke-$$

cleanup() {
  docker rm -f "$name-app" "$name-db" >/dev/null 2>&1 || true
  docker network rm "$name" >/dev/null 2>&1 || true
}
trap cleanup EXIT

wait_for() { # container, command...
  local container=$1
  shift
  for _ in $(seq 60); do
    if docker exec "$container" "$@" >/dev/null 2>&1; then return 0; fi
    if [ "$(docker inspect -f '{{.State.Running}}' "$container")" != true ]; then break; fi
    sleep 1
  done
  echo "$container did not start:"
  docker logs --tail 40 "$container"
  return 1
}

start_app() { # image
  docker rm -f "$name-app" >/dev/null 2>&1 || true
  docker run -d --name "$name-app" --network "$name" \
    -e DATABASE_URL="postgresql+psycopg://fitness:fitness@$name-db:5432/fitness" \
    -e DB_POOL_SIZE=2 -e DB_MAX_OVERFLOW=2 \
    -e DEV_LOGIN=1 -e ADMIN_EMAILS=admin@example.com \
    -e SECRET_KEY=smoke-test-only-0123456789abcdef0123456789 -e TASK_KEY=smoke \
    "$1" >/dev/null
  wait_for "$name-app" python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/api/health')"
}

docker network create "$name" >/dev/null
docker run -d --name "$name-db" --network "$name" \
  -e POSTGRES_USER=fitness -e POSTGRES_PASSWORD=fitness -e POSTGRES_DB=fitness \
  postgres:16-alpine >/dev/null
wait_for "$name-db" pg_isready -h 127.0.0.1 -U fitness

if [ -n "$live" ]; then
  echo "Creating the tables with the live version"
  start_app "$live"
fi

echo "Starting the new version"
start_app "$new"
if ! docker exec -i "$name-app" python - <"$here/smoke_test.py"; then
  docker logs --tail 40 "$name-app"
  exit 1
fi
