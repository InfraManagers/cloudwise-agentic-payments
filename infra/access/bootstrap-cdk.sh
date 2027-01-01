#!/usr/bin/env bash
set -euo pipefail

# Run from the repository root. This prepares CDK, but does not deploy the application.
CLOUDWISE_TEMPLATE="infra/access/cdk-permissions.json"
CLOUDWISE_PROFILE="luisfilipe"
CLOUDWISE_REGION="us-east-1"
CLOUDWISE_ACCOUNT="631570928305"
CLOUDWISE_EXECUTION_POLICY="arn:aws:iam::${CLOUDWISE_ACCOUNT}:policy/CloudWiseCdkExecution"
CLOUDWISE_EXECUTION_ROLE="cdk-hnb659fds-cfn-exec-role-${CLOUDWISE_ACCOUNT}-${CLOUDWISE_REGION}"

if [[ ! -f "$CLOUDWISE_TEMPLATE" ]]; then
  echo "Missing template: $CLOUDWISE_TEMPLATE"
  exit 1
fi

CLOUDWISE_CURRENT_ACCOUNT=$(aws sts get-caller-identity \
  --profile "$CLOUDWISE_PROFILE" --query Account --output text)
if [[ "$CLOUDWISE_CURRENT_ACCOUNT" != "$CLOUDWISE_ACCOUNT" ]]; then
  echo "Unexpected AWS account; stopped."
  exit 1
fi

CLOUDWISE_CHECKS=$(mktemp -d /tmp/cloudwise-cdk-validation-XXXXXX)
trap 'rm -rf "$CLOUDWISE_CHECKS"' EXIT

python3 - "$CLOUDWISE_TEMPLATE" "$CLOUDWISE_CHECKS" <<'PY'
import json, sys
from pathlib import Path
source=json.loads(Path(sys.argv[1]).read_text())
for name,r in source['Resources'].items():
    document=r['Properties']['PolicyDocument']
    assert len(json.dumps(document,separators=(',',':'))) <= 6144
    (Path(sys.argv[2])/(name+'.json')).write_text(json.dumps(document))
PY

aws cloudformation validate-template \
  --profile "$CLOUDWISE_PROFILE" --region "$CLOUDWISE_REGION" \
  --template-body "file://$CLOUDWISE_TEMPLATE" --output json

for CLOUDWISE_POLICY in RuntimeBoundary CdkExecutionPolicy; do
  aws accessanalyzer validate-policy \
    --profile "$CLOUDWISE_PROFILE" --region "$CLOUDWISE_REGION" \
    --policy-type IDENTITY_POLICY \
    --policy-document "file://$CLOUDWISE_CHECKS/$CLOUDWISE_POLICY.json" \
    --output json > "$CLOUDWISE_CHECKS/$CLOUDWISE_POLICY-findings.json"

  python3 - "$CLOUDWISE_POLICY" "$CLOUDWISE_CHECKS/$CLOUDWISE_POLICY-findings.json" <<'PY'
import json, sys
from pathlib import Path
findings=json.loads(Path(sys.argv[2]).read_text())['findings']
print(sys.argv[1]+': '+str(len(findings))+' IAM findings')
for f in findings:
    print(f['findingType']+': '+f['issueCode']+': '+f['findingDetails'])
if any(f['findingType']=='ERROR' for f in findings):
    raise SystemExit('IAM policy validation failed; no deployment performed.')
PY
done

aws cloudformation deploy \
  --profile "$CLOUDWISE_PROFILE" --region "$CLOUDWISE_REGION" \
  --stack-name cloudwise-cdk-permissions-dev \
  --template-file "$CLOUDWISE_TEMPLATE" \
  --capabilities CAPABILITY_NAMED_IAM \
  --no-fail-on-empty-changeset

docker run --rm \
  --mount "type=bind,source=$HOME/.aws,target=/root/.aws,readonly" \
  --env "AWS_PROFILE=$CLOUDWISE_PROFILE" \
  --env "AWS_REGION=$CLOUDWISE_REGION" \
  --env npm_config_cache=/tmp/cloudwise-npm-cache \
  node:24-bookworm-slim \
  npx --yes aws-cdk@2.1153.0 bootstrap \
    "aws://$CLOUDWISE_ACCOUNT/$CLOUDWISE_REGION" \
    --profile "$CLOUDWISE_PROFILE" \
    --cloudformation-execution-policies "$CLOUDWISE_EXECUTION_POLICY" \
    --custom-permissions-boundary CloudWiseCdkExecution \
    --termination-protection \
    --tags Project=CloudWise

aws iam get-role \
  --profile "$CLOUDWISE_PROFILE" \
  --role-name "$CLOUDWISE_EXECUTION_ROLE" \
  --query 'Role.PermissionsBoundary.PermissionsBoundaryArn' --output text \
  > "$CLOUDWISE_CHECKS/boundary.txt"

aws iam list-attached-role-policies \
  --profile "$CLOUDWISE_PROFILE" \
  --role-name "$CLOUDWISE_EXECUTION_ROLE" \
  --output json > "$CLOUDWISE_CHECKS/attached.json"

python3 - "$CLOUDWISE_CHECKS" "$CLOUDWISE_EXECUTION_POLICY" <<'PY'
import json, sys
from pathlib import Path
p=Path(sys.argv[1])
assert (p/'boundary.txt').read_text().strip()==sys.argv[2], 'Unexpected deployment boundary'
policies=json.loads((p/'attached.json').read_text())['AttachedPolicies']
assert {v['PolicyArn'] for v in policies}=={sys.argv[2]}, 'Unexpected execution policies'
print('OK: CDK bootstrap ready with the reviewed CloudWise execution policy and boundary.')
print('No application, private signer, wallet or signing key was deployed or changed by this script.')
PY
