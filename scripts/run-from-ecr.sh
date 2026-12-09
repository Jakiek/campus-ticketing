#!/usr/bin/env bash
# Prove the deployment path: remove the local image, pull it back from ECR and run it.
# Usage: ./scripts/run-from-ecr.sh [tag]   (default v2)
# Env: ENV_FILE (default ~/ticket-service.env), AWS_REGION (default us-east-1)
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/lib.sh

REGION="${AWS_REGION:-us-east-1}"
TAG="${1:-v2}"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
IMAGE="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com/ticket-service:$TAG"

aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${IMAGE%%/*}"
docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
docker rmi "$IMAGE" "ticket-service:$TAG" >/dev/null 2>&1 || true

echo "== docker pull $IMAGE"
docker pull "$IMAGE"
start_container "$IMAGE"
wait_health "http://localhost:$HOST_PORT" 60 || echo "WARNING: /health did not answer in 60s (see: docker logs $CONTAINER)"
docker ps --filter "name=$CONTAINER"
curl -s "http://localhost:$HOST_PORT/health"; echo
