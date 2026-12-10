#!/usr/bin/env bash
# ONE-TIME, run under an admin/root AWS session (e.g. AWS CloudShell logged
# in as the account root/admin user) -- NOT the evertj-local-dev profile,
# which deliberately has only PowerUserAccess (excludes all IAM actions).
# Same pattern as tools/grant_self_role_policy_access.sh, extended to cover
# CreateRole since this is a brand-new role rather than an existing one.
#
# Grants evertj-local-dev just enough IAM access to create and manage
# exactly one role -- grower-portal-lambda-role -- for the new Grower
# Comms Portal Lambda. It can still never touch any other role, create
# IAM users, or do anything else IAM-related.
#
# Safe to re-run -- put-user-policy overwrites the named inline policy.

set -euo pipefail

ACCOUNT_ID="677513501349"
IAM_USER="evertj-local-dev"
POLICY_NAME="self-serve-grower-portal-role"
ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/grower-portal-lambda-role"

POLICY_FILE="${TMPDIR:-.}/self-serve-grower-portal-role.json"
cat > "${POLICY_FILE}" <<POLICY
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "SelfServeGrowerPortalRole",
      "Effect": "Allow",
      "Action": [
        "iam:CreateRole",
        "iam:GetRole",
        "iam:PutRolePolicy",
        "iam:GetRolePolicy",
        "iam:ListRolePolicies",
        "iam:AttachRolePolicy",
        "iam:ListAttachedRolePolicies",
        "iam:PassRole"
      ],
      "Resource": "${ROLE_ARN}"
    }
  ]
}
POLICY

echo "Attaching inline policy ${POLICY_NAME} to IAM user ${IAM_USER}..."
aws iam put-user-policy \
  --user-name "${IAM_USER}" \
  --policy-name "${POLICY_NAME}" \
  --policy-document "file://${POLICY_FILE}"

echo "Done. evertj-local-dev can now self-serve CreateRole/PutRolePolicy on just grower-portal-lambda-role."
