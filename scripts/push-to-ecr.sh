#!/usr/bin/env bash
# Tag the local image and push it to the private ECR repository "ticket-service".
# Credentials: an instance profile if available, otherwise temporary lab session
# credentials in ~/.aws/credentials (remove them after pushing).
# Usage: ./scripts/push-to-ecr.sh [tag]   (default v2)
set -euo pipefail
REGION="${AWS_REGION:-us-east-1}"
REPO=ticket-service
TAG="${1:-v2}"

ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REGISTRY="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com"
echo "== account $ACCOUNT, registry $REGISTRY"

aws ecr describe-repositories --repository-names "$REPO" --region "$REGION" >/dev/null 2>&1 \
  || aws ecr create-repository --repository-name "$REPO" --region "$REGION" \
       --image-scanning-configuration scanOnPush=true >/dev/null

echo "== docker login"
aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "$REGISTRY"

echo "== tag & push"
docker tag "ticket-service:$TAG" "$REGISTRY/$REPO:$TAG"
docker tag "ticket-service:$TAG" "$REGISTRY/$REPO:latest"
docker push "$REGISTRY/$REPO:$TAG"
docker push "$REGISTRY/$REPO:latest"

echo "== images in ECR"
aws ecr describe-images --repository-name "$REPO" --region "$REGION" \
  --query 'imageDetails[].{tags:imageTags,pushedAt:imagePushedAt,sizeBytes:imageSizeInBytes}' --output table
