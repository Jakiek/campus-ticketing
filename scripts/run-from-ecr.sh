#!/usr/bin/env bash
# Prove the deployment path: remove the local image, pull it back from ECR and run it.
# Usage: ./scripts/run-from-ecr.sh [tag]   (default v1)
set -euo pipefail
REGION="${AWS_REGION:-us-east-1}"
TAG="${1:-v1}"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
IMAGE="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com/ticket-service:$TAG"

aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${IMAGE%%/*}"
docker rm -f ticket-service >/dev/null 2>&1 || true
docker rmi "$IMAGE" ticket-service:v1 >/dev/null 2>&1 || true

echo "== docker pull $IMAGE"
docker pull "$IMAGE"
docker run -d --name ticket-service --restart unless-stopped \
  -p 8080:8000 -v ticket-data:/data "$IMAGE"
sleep 3
docker ps --filter name=ticket-service
curl -s http://localhost:8080/health; echo
