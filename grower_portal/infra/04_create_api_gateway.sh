#!/usr/bin/env bash
# One-time bootstrap: creates the HTTP API Gateway in front of the
# grower-portal-api Lambda, with a Cognito JWT authorizer (API Gateway
# validates the token before the Lambda ever runs -- no custom auth code
# needed) attached to one "{method} /{proxy+}" route per HTTP method,
# since the Lambda does its own internal routing by rawPath. Deliberately
# NOT a single "ANY /{proxy+}" route: ANY also claims OPTIONS, which would
# route CORS preflight requests through the JWT authorizer and reject them
# (preflight requests carry no Authorization header) -- leaving OPTIONS
# unclaimed lets API Gateway's built-in CORS preflight handling respond
# instead, without ever invoking the authorizer or the Lambda.
#
# Safe to re-run: every create call is guarded by an existence/list check.
# Writes the resulting API endpoint to grower_portal/infra/api.env.

set -euo pipefail

ACCOUNT_ID="677513501349"
REGION="us-east-2"
PROFILE="evertj-dev"
API_NAME="grower-portal-api"
FUNCTION_NAME="grower-portal-api"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -W 2>/dev/null || pwd)"

# shellcheck disable=SC1091
source "${SCRIPT_DIR}/cognito.env"

aws_() { aws --profile "${PROFILE}" --region "${REGION}" "$@"; }

LAMBDA_ARN="arn:aws:lambda:${REGION}:${ACCOUNT_ID}:function:${FUNCTION_NAME}"

echo "Checking API ${API_NAME}..."
API_ID=$(aws_ apigatewayv2 get-apis --query "Items[?Name=='${API_NAME}'].ApiId | [0]" --output text)
if [ "${API_ID}" != "None" ] && [ -n "${API_ID}" ]; then
  echo "  already exists: ${API_ID}"
else
  API_ID=$(aws_ apigatewayv2 create-api \
    --name "${API_NAME}" \
    --protocol-type HTTP \
    --cors-configuration 'AllowOrigins=*,AllowMethods=GET,POST,PUT,DELETE,OPTIONS,AllowHeaders=Content-Type,Authorization' \
    --query "ApiId" --output text)
  echo "  created: ${API_ID}"
fi

echo "Checking integration..."
INTEGRATION_ID=$(aws_ apigatewayv2 get-integrations --api-id "${API_ID}" \
  --query "Items[?IntegrationUri=='${LAMBDA_ARN}'].IntegrationId | [0]" --output text)
if [ "${INTEGRATION_ID}" != "None" ] && [ -n "${INTEGRATION_ID}" ]; then
  echo "  already exists: ${INTEGRATION_ID}"
else
  INTEGRATION_ID=$(aws_ apigatewayv2 create-integration \
    --api-id "${API_ID}" \
    --integration-type AWS_PROXY \
    --integration-uri "${LAMBDA_ARN}" \
    --payload-format-version 2.0 \
    --integration-method POST \
    --query "IntegrationId" --output text)
  echo "  created: ${INTEGRATION_ID}"
fi

echo "Checking Cognito JWT authorizer..."
ISSUER="https://cognito-idp.${REGION}.amazonaws.com/${USER_POOL_ID}"
AUTHORIZER_ID=$(aws_ apigatewayv2 get-authorizers --api-id "${API_ID}" \
  --query "Items[?Name=='cognito-jwt'].AuthorizerId | [0]" --output text)
if [ "${AUTHORIZER_ID}" != "None" ] && [ -n "${AUTHORIZER_ID}" ]; then
  echo "  already exists: ${AUTHORIZER_ID}"
else
  AUTHORIZER_ID=$(aws_ apigatewayv2 create-authorizer \
    --api-id "${API_ID}" \
    --authorizer-type JWT \
    --identity-source '$request.header.Authorization' \
    --name cognito-jwt \
    --jwt-configuration "Audience=${USER_POOL_CLIENT_ID},Issuer=${ISSUER}" \
    --query "AuthorizerId" --output text)
  echo "  created: ${AUTHORIZER_ID}"
fi

echo "Checking per-method routes (OPTIONS deliberately excluded -- see header comment)..."
for METHOD in GET POST PUT DELETE; do
  ROUTE_KEY="${METHOD} /{proxy+}"
  ROUTE_ID=$(aws_ apigatewayv2 get-routes --api-id "${API_ID}" \
    --query "Items[?RouteKey=='${ROUTE_KEY}'].RouteId | [0]" --output text)
  if [ "${ROUTE_ID}" != "None" ] && [ -n "${ROUTE_ID}" ]; then
    echo "  ${ROUTE_KEY} already exists: ${ROUTE_ID}, ensuring it's wired to the authorizer..."
    aws_ apigatewayv2 update-route --api-id "${API_ID}" --route-id "${ROUTE_ID}" \
      --target "integrations/${INTEGRATION_ID}" \
      --authorization-type JWT --authorizer-id "${AUTHORIZER_ID}" >/dev/null
  else
    ROUTE_ID=$(aws_ apigatewayv2 create-route \
      --api-id "${API_ID}" \
      --route-key "${ROUTE_KEY}" \
      --target "integrations/${INTEGRATION_ID}" \
      --authorization-type JWT \
      --authorizer-id "${AUTHORIZER_ID}" \
      --query "RouteId" --output text)
    echo "  ${ROUTE_KEY} created: ${ROUTE_ID}"
  fi
done

echo "Checking \$default stage..."
if aws_ apigatewayv2 get-stage --api-id "${API_ID}" --stage-name '$default' >/dev/null 2>&1; then
  echo "  already exists."
else
  aws_ apigatewayv2 create-stage --api-id "${API_ID}" --stage-name '$default' --auto-deploy >/dev/null
  echo "  created with auto-deploy."
fi

echo "Granting API Gateway permission to invoke the Lambda..."
aws_ lambda add-permission \
  --function-name "${FUNCTION_NAME}" \
  --statement-id apigateway-invoke \
  --action lambda:InvokeFunction \
  --principal apigateway.amazonaws.com \
  --source-arn "arn:aws:execute-api:${REGION}:${ACCOUNT_ID}:${API_ID}/*/*/*" \
  >/dev/null 2>&1 || echo "  (permission already exists, skipping)"

API_ENDPOINT=$(aws_ apigatewayv2 get-api --api-id "${API_ID}" --query "ApiEndpoint" --output text)

cat > "${SCRIPT_DIR}/api.env" <<ENV
# Generated by 04_create_api_gateway.sh
API_ID=${API_ID}
API_ENDPOINT=${API_ENDPOINT}
ENV

echo
echo "Done. API endpoint: ${API_ENDPOINT}"
