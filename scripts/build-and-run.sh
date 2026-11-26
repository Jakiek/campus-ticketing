#!/usr/bin/env bash
# Build the ticket-service image on EC2 and run it on port 8080.
# Usage (from repo root):  ./scripts/build-and-run.sh
set -euo pipefail
cd "$(dirname "$0")/.."

IMAGE=ticket-service:v1

echo "== docker build $IMAGE"
docker build -t "$IMAGE" ./ticket-service

echo "== (re)start container"
docker volume create ticket-data >/dev/null
docker rm -f ticket-service >/dev/null 2>&1 || true
docker run -d --name ticket-service --restart unless-stopped \
  -p 8080:8000 -v ticket-data:/data "$IMAGE"

echo "== waiting for /health"
for i in $(seq 1 20); do
  if curl -fs http://localhost:8080/health >/dev/null; then break; fi
  sleep 1
done
curl -s http://localhost:8080/health; echo
echo
docker images ticket-service
echo
docker ps --filter name=ticket-service
