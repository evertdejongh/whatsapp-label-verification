#!/usr/bin/env bash
# Builds and deploys the frontend to staging or production, matching
# DoleFrontEnd's documented deploy recipe: build -> s3 sync --acl
# public-read --delete -> CloudFront invalidation.
#
# Usage: deploy_frontend.sh <staging|production>

set -euo pipefail

ENV_NAME="${1:?Usage: deploy_frontend.sh <staging|production>}"
PROFILE="evertj-dev"
REGION="us-east-2"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -W 2>/dev/null || pwd)"
FRONTEND_DIR="${SCRIPT_DIR}/../frontend"

# shellcheck disable=SC1090
source "${SCRIPT_DIR}/hosting-${ENV_NAME}.env"

echo "Building frontend..."
( cd "${FRONTEND_DIR}" && npm run build )

echo "Syncing to s3://${BUCKET}..."
aws s3 sync "${FRONTEND_DIR}/build" "s3://${BUCKET}" --acl public-read --delete \
  --region "${REGION}" --profile "${PROFILE}"

echo "Invalidating CloudFront distribution ${DISTRIBUTION_ID}..."
aws cloudfront create-invalidation --distribution-id "${DISTRIBUTION_ID}" --paths "/*" \
  --region "${REGION}" --profile "${PROFILE}" >/dev/null

echo "Done. ${ENV_NAME}: ${URL}"
