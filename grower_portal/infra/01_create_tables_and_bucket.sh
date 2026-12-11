#!/usr/bin/env bash
# One-time bootstrap: creates the 8 DynamoDB tables and the S3 bucket for the
# new Grower Comms Portal. Mirrors the whatsapp-* tables' convention
# (PAY_PER_REQUEST billing, simple hash/range keys, no GSIs for v1).
#
# Safe to re-run: every create call is guarded by a describe/head check, so
# existing resources are left untouched and only missing ones are created.

set -euo pipefail

ACCOUNT_ID="677513501349"
REGION="us-east-2"
PROFILE="evertj-dev"
BUCKET="dole-grower-portal-${ACCOUNT_ID}-${REGION}"

aws_() { aws --profile "${PROFILE}" --region "${REGION}" "$@"; }

create_table_if_missing() {
  local name="$1"; shift
  if aws_ dynamodb describe-table --table-name "${name}" >/dev/null 2>&1; then
    echo "Table ${name} already exists, skipping."
    return
  fi
  echo "Creating table ${name}..."
  aws_ dynamodb create-table --table-name "${name}" --billing-mode PAY_PER_REQUEST "$@" >/dev/null
  aws_ dynamodb wait table-exists --table-name "${name}"
  echo "  done."
}

create_table_if_missing grower-portal-users \
  --attribute-definitions AttributeName=user_id,AttributeType=S \
  --key-schema AttributeName=user_id,KeyType=HASH

create_table_if_missing grower-portal-groups \
  --attribute-definitions AttributeName=group_id,AttributeType=S \
  --key-schema AttributeName=group_id,KeyType=HASH

create_table_if_missing grower-portal-categories \
  --attribute-definitions AttributeName=category_id,AttributeType=S \
  --key-schema AttributeName=category_id,KeyType=HASH

create_table_if_missing grower-portal-posts \
  --attribute-definitions AttributeName=post_id,AttributeType=S \
  --key-schema AttributeName=post_id,KeyType=HASH

create_table_if_missing grower-portal-events \
  --attribute-definitions AttributeName=event_id,AttributeType=S \
  --key-schema AttributeName=event_id,KeyType=HASH

create_table_if_missing grower-portal-documents \
  --attribute-definitions AttributeName=doc_id,AttributeType=S \
  --key-schema AttributeName=doc_id,KeyType=HASH

create_table_if_missing grower-portal-messages \
  --attribute-definitions AttributeName=group_id,AttributeType=S AttributeName=sort_key,AttributeType=S \
  --key-schema AttributeName=group_id,KeyType=HASH AttributeName=sort_key,KeyType=RANGE

create_table_if_missing grower-portal-notify-log \
  --attribute-definitions AttributeName=item_id,AttributeType=S AttributeName=sort_key,AttributeType=S \
  --key-schema AttributeName=item_id,KeyType=HASH AttributeName=sort_key,KeyType=RANGE

echo
if aws_ s3api head-bucket --bucket "${BUCKET}" >/dev/null 2>&1; then
  echo "Bucket ${BUCKET} already exists, skipping."
else
  echo "Creating bucket ${BUCKET}..."
  aws_ s3api create-bucket --bucket "${BUCKET}" \
    --create-bucket-configuration LocationConstraint="${REGION}" >/dev/null
  aws_ s3api put-public-access-block --bucket "${BUCKET}" --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
  echo "  done (public access blocked; served only via presigned URLs)."
fi

echo
echo "All tables and bucket ready."
