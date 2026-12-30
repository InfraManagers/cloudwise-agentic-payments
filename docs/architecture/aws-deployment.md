# CloudWise AWS Deployment Architecture

## Status

Preliminary AWS feasibility assessment completed on 2026-12-30.

No CloudWise resources were provisioned during this architecture stage.

## Target Environment

- AWS Region: us-east-1.
- Infrastructure as code: AWS CDK with TypeScript.
- Existing Payments KMS infrastructure: CloudFormation.
- Language model: Claude Haiku 4.5.
- Inference profile: us.anthropic.claude-haiku-4-5-20251001-v1:0.

## Target Architecture

| Component | AWS Service |
| --- | --- |
| Frontend hosting | AWS Amplify Hosting |
| Authentication | Amazon Cognito |
| Public backend API | Amazon API Gateway |
| API orchestration | AWS Lambda |
| Buyer agent | Amazon Bedrock AgentCore Runtime |
| Model inference | Amazon Bedrock |
| Persistent state | Amazon DynamoDB |
| Payment signing | AWS KMS |
| Container images | Amazon ECR |
| Observability | Amazon CloudWatch |
| Access control | AWS IAM |

The final Seller and Payments hosting mechanism remains subject to
runtime compatibility, security requirements and account permissions.

## Preliminary Feasibility Results

| Service | Result |
| --- | --- |
| STS | Authenticated successfully |
| Bedrock | Foundation model metadata accessible |
| AgentCore | Runtime listing permitted |
| Cognito | User pool listing permitted |
| Amplify | Application listing permitted |
| CloudFormation | Stack listing permitted |
| DynamoDB | Table listing permitted |
| Lambda | Function listing permitted |
| API Gateway v2 | API listing permitted |
| ECR | Repository listing permitted |
| KMS | Alias listing permitted |
| CloudFront | Explicit SCP deny on distribution listing |

These results establish preliminary access only.

Resource creation, runtime invocation, role assumption and deployment
permissions have not been validated.

## Frontend Hosting Decision

AWS Amplify Hosting is the preferred frontend deployment option.

Direct CloudFront provisioning is not planned because the current
account has an explicit SCP restriction on CloudFront access.

Amplify was identified as an alternative based on instructor guidance.

Amplify application creation, deployment and HTTPS access must be
verified during infrastructure implementation.

If Amplify is also restricted, the team must coordinate an approved
AWS hosting alternative with the instructor.

A local-only frontend does not satisfy the final deployment requirement.

## Existing AWS Resources

A CDKToolkit stack and its container asset repository already exist.

Their suitability must be confirmed before reuse.

Existing SmartTrip resources must remain isolated from CloudWise.

Organization-managed stacks and resources must not be modified.

## Payments Infrastructure

Payments already includes a CloudFormation template defining:

- Buyer asymmetric signing key.
- Seller receive-only key.
- Dedicated PaymentRole.
- Restricted KMS signing permissions.
- Retained KMS keys.

CloudWise KMS aliases were not found in the inspected account and region.

The team must confirm the account, region, stack outputs and authorized
runtime role with the Payments owner.

Do not create duplicate keys or reuse SmartTrip signing keys.

The final Payments runtime must use the authorized PaymentRole and
temporary AWS credentials.

## Deployment Sequence

1. Confirm account permissions and existing Payments resources.
2. Validate Amplify hosting feasibility early.
3. Provision CloudWise persistence and IAM boundaries.
4. Provision Cognito authentication.
5. Build and publish required container images.
6. Deploy the Buyer agent and backend API.
7. Deploy Seller and Payments services.
8. Deploy the frontend and configure authentication callbacks.
9. Validate authenticated end-to-end flows.
10. Execute security, payment and recovery scenarios.

## Operational Requirements

- Use project-specific resource names and tags.
- Apply least-privilege IAM policies.
- Configure appropriate log retention.
- Avoid logging sensitive payment or authentication data.
- Monitor application errors and financial state transitions.
- Document deployment and cleanup procedures.
- Account for AWS, model inference and payment-related costs.

## Final Acceptance

The complete application must operate through AWS-hosted endpoints
with local development services stopped.

The team must demonstrate authenticated access, tenant isolation,
agent decision-making, authorized testnet payment, delivery consumption
and confirmation-loss recovery.

Successful deployment must be supported by reproducible instructions,
executed tests and final presentation evidence.
