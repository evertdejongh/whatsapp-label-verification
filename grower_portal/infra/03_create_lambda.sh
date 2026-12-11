#!/usr/bin/env bash
# One-time bootstrap: creates the grower-portal-lambda execution role (least
# privilege: the 7 new DynamoDB tables, this app's own S3 prefixes, the two
# existing SSM WhatsApp secrets read-only, and Cognito admin-user management
# scoped to the dole-grower-portal pool only) and the Lambda function itself.
#
# Safe to re-run: role/policy/function creation is all guarded by existence
# checks; put-role-policy overwrites the named inline policy each time.
#
# Requires grower_portal/infra/cognito.env (from 02_create_cognito_pool.sh).

set -euo pipefail

ACCOUNT_ID="677513501349"
REGION="us-east-2"
PROFILE="evertj-dev"
FUNCTION_NAME="grower-portal-api"
ROLE_NAME="grower-portal-lambda-role"
BUCKET="dole-grower-portal-${ACCOUNT_ID}-${REGION}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -W 2>/dev/null || pwd)"
LAMBDA_SRC="${SCRIPT_DIR}/../grower_portal_lambda.py"

# shellcheck disable=SC1091
source "${SCRIPT_DIR}/cognito.env"

aws_() { aws --profile "${PROFILE}" --region "${REGION}" "$@"; }

echo "Checking role ${ROLE_NAME}..."
if aws_ iam get-role --role-name "${ROLE_NAME}" >/dev/null 2>&1; then
  echo "  already exists."
else
  TRUST_FILE="${SCRIPT_DIR}/grower-portal-trust-policy.json"
  cat > "${TRUST_FILE}" <<JSON
{
  "Version": "2012-10-17",
  "Statement": [
    {"Effect": "Allow", "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}
  ]
}
JSON
  aws_ iam create-role --role-name "${ROLE_NAME}" --assume-role-policy-document "file://${TRUST_FILE}" >/dev/null
  echo "  created."
  echo "  Waiting for role propagation..."
  sleep 10
fi

echo "Attaching AWSLambdaBasicExecutionRole (CloudWatch Logs)..."
aws_ iam attach-role-policy --role-name "${ROLE_NAME}" \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole

TABLES_JSON=""
for t in grower-portal-users grower-portal-groups grower-portal-categories grower-portal-posts grower-portal-events \
         grower-portal-documents grower-portal-messages grower-portal-notify-log; do
  [ -n "${TABLES_JSON}" ] && TABLES_JSON="${TABLES_JSON},"
  TABLES_JSON="${TABLES_JSON}\"arn:aws:dynamodb:${REGION}:${ACCOUNT_ID}:table/${t}\""
done

POLICY_FILE="${SCRIPT_DIR}/grower-portal-lambda-policy.json"
cat > "${POLICY_FILE}" <<JSON
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "GrowerPortalTables",
      "Effect": "Allow",
      "Action": ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem", "dynamodb:Query", "dynamodb:Scan"],
      "Resource": [${TABLES_JSON}]
    },
    {
      "Sid": "AgentAddressesReadOnly",
      "Effect": "Allow",
      "Action": ["dynamodb:GetItem"],
      "Resource": "arn:aws:dynamodb:${REGION}:${ACCOUNT_ID}:table/whatsapp-agent-addresses"
    },
    {
      "Sid": "GrowerPortalBucket",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::${BUCKET}/*"
    },
    {
      "Sid": "WhatsAppCredsReadOnly",
      "Effect": "Allow",
      "Action": ["ssm:GetParameter"],
      "Resource": [
        "arn:aws:ssm:${REGION}:${ACCOUNT_ID}:parameter/whatsapp/access_token",
        "arn:aws:ssm:${REGION}:${ACCOUNT_ID}:parameter/whatsapp/phone_number_id"
      ]
    },
    {
      "Sid": "CognitoAdminUserManagement",
      "Effect": "Allow",
      "Action": ["cognito-idp:AdminCreateUser", "cognito-idp:AdminAddUserToGroup", "cognito-idp:AdminDisableUser", "cognito-idp:AdminEnableUser"],
      "Resource": "arn:aws:cognito-idp:${REGION}:${ACCOUNT_ID}:userpool/${USER_POOL_ID}"
    }
  ]
}
JSON

echo "Attaching inline policy grower-portal-access..."
aws_ iam put-role-policy --role-name "${ROLE_NAME}" --policy-name grower-portal-access \
  --policy-document "file://${POLICY_FILE}"

ROLE_ARN=$(aws_ iam get-role --role-name "${ROLE_NAME}" --query "Role.Arn" --output text)

ZIP_FILE="${SCRIPT_DIR}/grower_portal_lambda.zip"
rm -f "${ZIP_FILE}"
python -c "
import zipfile
zipfile.ZipFile(r'${ZIP_FILE}', 'w', zipfile.ZIP_DEFLATED).write(r'${LAMBDA_SRC}', 'grower_portal_lambda.py')
"

echo "Checking function ${FUNCTION_NAME}..."
if aws_ lambda get-function --function-name "${FUNCTION_NAME}" >/dev/null 2>&1; then
  echo "  already exists, updating code..."
  aws_ lambda update-function-code --function-name "${FUNCTION_NAME}" --zip-file "fileb://${ZIP_FILE}" >/dev/null
else
  echo "  creating..."
  aws_ lambda create-function \
    --function-name "${FUNCTION_NAME}" \
    --runtime python3.12 \
    --role "${ROLE_ARN}" \
    --handler grower_portal_lambda.lambda_handler \
    --timeout 15 \
    --memory-size 256 \
    --zip-file "fileb://${ZIP_FILE}" \
    --environment "Variables={USER_POOL_ID=${USER_POOL_ID}}" >/dev/null
fi

echo "Done. Function: ${FUNCTION_NAME}"
