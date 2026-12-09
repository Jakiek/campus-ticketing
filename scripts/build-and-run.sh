#!/usr/bin/env bash
# Build the ticket-service image on EC2 and run it on port 8080.
# Usage (from repo root):  ./scripts/build-and-run.sh [tag]     (default v2)
# Env: ENV_FILE (default ~/ticket-service.env) holds DB_HOST, DB_USER, DB_PASSWORD, ...
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/lib.sh

IMAGE="ticket-service:${1:-v2}"

echo "== docker build $IMAGE"
docker build -t "$IMAGE" ./ticket-service

echo "== (re)start container"
start_container "$IMAGE"

echo "== waiting for /health"
wait_health "http://localhost:$HOST_PORT" 60 || echo "WARNING: /health did not answer in 60s (see: docker logs $CONTAINER)"
curl -s "http://localhost:$HOST_PORT/health"; echo
echo
docker images ticket-service
echo
docker ps --filter "name=$CONTAINER"
