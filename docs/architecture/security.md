# CloudWise Security Architecture

## Status

Implemented security controls for the AWS-hosted MVP.
Evidence and the distinction between AWS exercises and automated tests
are recorded in [technical validation](../technical-validation.md).

## Authentication

The frontend uses Amazon Cognito User Pools with a public app client, no
client secret and SRP through AWS Amplify Auth. It forwards access tokens to
Buyer; Buyer forwards the authenticated access token to Seller.

Buyer and Seller use Lambda Function URLs. Their protected FastAPI routes
validate the JWT signature through Cognito JWKS, issuer, expiration,
required claims, access-token usage and client_id in the Python backend.
The private signer independently validates the access token.

API Gateway, a Gateway JWT authorizer and an OAuth redirect/PKCE login flow
are not used in this implementation. Health and catalog endpoints are
public. The standalone Buyer POST /analysis route is development-only;
production analysis uses authenticated task creation.

## Identity and Tenant Isolation

The authenticated Cognito subject identifies the user.

Company membership must be resolved from trusted backend data.

User and company identifiers supplied through prompts or request
payloads must not establish authorization.

Every protected task, order, payment, delivery and receipt operation
must validate ownership and company membership.

Internal service calls must use authenticated identities and trusted
authorization context.

DynamoDB partitioning must support company isolation. Application-level
authorization remains mandatory.

## Financial Authorization

The language model must not grant financial authority.

Deterministic policies must validate:

- Authenticated identity and task ownership.
- Approved operation and authorization validity.
- Per-purchase and applicable aggregate spending limits.
- Available budget including pending reservations.
- Allowed network, asset and recipient.
- Exact authorized payment amount.
- Offer version and order binding.
- Required human approval.

A user prompt cannot override these controls.

## Budget Enforcement

Financial amounts must use integer arithmetic.

Budget reservations must be durable and protected against concurrent
spending.

Pending reservations must remain accounted for until reconciliation
establishes a safe terminal outcome.

Process-local locks alone are insufficient for distributed enforcement.

## Key Protection

The existing Payments architecture uses AWS KMS asymmetric signing keys.

Private signing keys must not be exported or stored in source code,
environment files, containers or frontend applications.

The Buyer signing key policy explicitly restricts signing to the
dedicated PaymentRole.

The private signing Lambda runs directly with PaymentRole temporary
credentials. Its trust permits the Lambda service. The role policy allows
kms:Sign on the Buyer key only with the exact unqualified signer ARN in
lambda:SourceFunctionArn and explicitly denies absent or different sources.
Buyer and Seller have a permissions boundary denying direct signing,
role assumption and IAM administration. Seller may invoke the signer; the
worker still enforces persisted identity, order and authorization checks.
The source-function condition belongs to the IAM identity policy; the KMS
key policy separately denies signing outside PaymentRole.

The language model and frontend must not receive direct KMS signing
permissions.

The existing Seller key is configured for receiving payments with
signing explicitly denied.

## Payment Recovery

Persist payment attempts and authorization nonces before signing.

Verify blockchain settlement before recording financial confirmation.

Transport failures must not trigger automatic duplicate payments.

Use conditional and transactional persistence to protect state
transitions and prevent conflicting updates.

Uncertain or ambiguous settlement outcomes require reconciliation
or manual review.

## Secrets and Logging

Use IAM roles and temporary AWS credentials.

Never commit credentials, private keys, bearer tokens or reusable
payment signatures.

Logs and demonstration evidence must exclude sensitive authentication
and payment material.

Audit records must link decisions, authorization, order, payment,
amount, status and delivery to the originating task.

## Required Security Tests

- Missing, invalid or expired authentication.
- Cross-user and cross-company resource access.
- Unauthorized recipient, asset, network or amount.
- Insufficient budget and concurrent reservations.
- Expired or missing financial authorization.
- Prompt-based attempts to override financial policy.
- Duplicate order and payment attempts.
- Confirmation loss and pending settlement recovery.
- Seller or payment provider unavailability.

## Repository Security

Changes must follow the protected-main workflow, independent review,
required checks and automated security scanning.

CodeQL, Semgrep, secret scanning and dependency security controls
support the development process.

Security claims must be supported by executed tests and reviewed
deployment evidence. IAM simulation is not a live denied KMS request.
When source-function simulation diverges from runtime behavior, retain the
limitation and use inspected policies plus existing CloudTrail Sign events
for the positive runtime evidence; do not weaken conditions to pass a simulation.
