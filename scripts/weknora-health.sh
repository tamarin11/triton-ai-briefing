#!/bin/sh
set -u
cd "$(dirname "$0")/../weknora" || exit 1
down() {
    echo "DOWN ($1)" >&2
    exit 1
}
docker info >/dev/null 2>&1 || down "Docker daemon"
endpoint=$(docker compose port frontend 80 2>/dev/null) || down "frontend"
for service in app docreader; do
    id=$(docker compose ps -q "$service" 2>/dev/null) || down "$service"
    state=$(docker inspect --format '{{.State.Health.Status}}' "$id" 2>/dev/null) || down "$service"
    [ "$state" = healthy ] || down "$service"
done
curl --noproxy '*' --max-time 5 -fsS "http://$endpoint/" >/dev/null || down "UI"
echo "OK http://$endpoint/"
