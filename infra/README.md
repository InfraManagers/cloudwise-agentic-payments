# CloudWise AWS Infrastructure

AWS CDK infrastructure for the CloudWise Agentic Payments platform.

## Resources

- Amazon Cognito user pool and public application client.
- DynamoDB ownership and financial orders tables.
- Buyer and Seller Lambda APIs.
- Amazon Bedrock AgentCore Runtime.
- Isolated IAM execution roles and CloudWatch logs.

The private financial signing worker and existing KMS keys are
managed separately by the Payments implementation.

## Local validation

Run from the infra directory:

    npm ci
    npm run build
    npm test -- --runInBand
    npx cdk synth --no-lookups --quiet

## Dependency security

The npm audit performed on 2027-01-01 identified three moderate
vulnerabilities involving CDK transitive glob-matching dependencies.

The affected dependencies are infrastructure tooling, not the
Python application runtime.

CI reports moderate findings and blocks high or critical findings.
The moderate findings remain unresolved and must be reassessed
when compatible patched dependencies become available.

Do not apply forced dependency downgrades without validation.

## Deployment prerequisites

- Authorized AWS deployment role and CDK bootstrap.
- Reviewed private signing runtime integration.
- Shared Cognito and DynamoDB configuration.
- Operator-controlled financial policies.
- Frontend HTTPS origin.

Local synthesis and unit tests do not establish successful AWS
deployment or effective runtime permissions.
