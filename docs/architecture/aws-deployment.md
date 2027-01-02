# CloudWise AWS Deployment Architecture

## Status and environment

The MVP is deployed in account 631570928305, region us-east-1, and was
technically validated on 2027-01-02. Initial feasibility notes from
2026-12-30 are superseded by this implemented topology.

[Technical validation and transaction evidence](../technical-validation.md).

| Component | Implemented hosting |
| --- | --- |
| Frontend | Amplify Hosting, manually uploaded static Vite build |
| Authentication | Cognito User Pool and public SRP app client |
| Buyer and Seller APIs | Separate Lambda containers with Function URLs |
| Intelligent agent | Strands on Bedrock AgentCore Runtime |
| Model inference | Bedrock Claude Haiku 4.5 inference profile |
| Identity and tasks | DynamoDB cloudwise-ownership |
| Orders and financial state | DynamoDB cloudwise-orders |
| Payment signing | Private Lambda using PaymentRole and the Buyer KMS key |
| Containers | ECR |
| Logs and signing audit | CloudWatch and CloudTrail |

The validated topology uses application-level JWT validation, not API Gateway.
The frontend URL is https://main.d3tefr6tcnw4cr.amplifyapp.com/.

## Infrastructure ownership

| Stack | Source and responsibility |
| --- | --- |
| cloudwise-platform | infra/ CDK app; Buyer, Seller, Cognito, tables and AgentCore |
| cloudwise-payments-dev | payments/infra/kms.yaml; existing keys and PaymentRole |
| cloudwise-signing-registry-dev | payments/infra/signing-registry.yaml; signer ECR repository |
| cloudwise-signing-runtime-dev | payments/infra/signing-runtime.yaml; private signer and invocation permissions |
| cloudwise-heleno-access-dev | infra/access/heleno-deploy.yaml; individual deployment access |
| cloudwise-cdk-permissions-dev | infra/access/cdk-permissions.json; scoped execution policy and boundaries |
| CDKToolkit | CDK bootstrap resources |
| cloudwise-frontend-hosting-dev | infra/access/amplify-hosting.json; static Amplify app and main branch |

The CDK construct ID is CloudWisePlatformStack; its physical stack name is
cloudwise-platform. Existing financial keys and roles are reused. Container
images for the private signer are pinned by sha256 digest.

## Validate and inspect

Use an individually authorized AWS CLI profile in the project account.
Do not share credentials. From infra/, local validation is:

```bash
npm ci
npm run build
npm test -- --runInBand
npx cdk synth --no-lookups --quiet
```

Read the deployed outputs before configuring dependent services:

```bash
aws sts get-caller-identity
aws cloudformation describe-stacks --region us-east-1 \
  --stack-name cloudwise-platform --query 'Stacks[0].Outputs'
aws cloudformation describe-stacks --region us-east-1 \
  --stack-name cloudwise-signing-runtime-dev --query 'Stacks[0].Outputs'
```

Local build/synthesis does not deploy. Use reviewed IaC changes and the
scoped deployment role. Preserve existing stack parameters when updating a
single configuration value. Do not rerun bootstrap for an application update.

## Configuration that must agree

- Buyer: Cognito pool/client, ownership table, Seller URL, AgentCore runtime
  ARN and FrontendUrl for the browser origin.
- Seller and signer: the same Cognito pool/client, ownership/orders tables
  and exactly the same CLOUDWISE_FINANCIAL_POLICIES JSON.
- Seller: SellerAddress CDK parameter supplies SELLER_ADDRESS;
  SigningFunctionArn supplies PAYMENTS_SIGNING_FUNCTION_ARN.
- Signer only: PAYMENTS_KMS_KEY_ARN identifies the existing Buyer key.
- Seller: BASE_SEPOLIA_RPC_URL for independent transfer verification.

The authorized Seller is 0x12189efF203Be540a71552D257e54c1DAF0C3F80, as
configured in payments/signature.py. An absent SellerAddress keeps catalog
offers unavailable; a configured recipient still requires financial approval.
An empty financial policy configuration denies authorization.

The financial provider fixes the MVP network, token, recipients, offers and
action in code. Policy JSON supplies owner, version, budget_id, integer
limits and timezone-aware validity. A policy update changes its version,
preserves the existing budget_id and committed spending, and must be
synchronized across Seller and signer before purchases resume. The
operator-provisioned company IDs and policy validity are environment-specific.

## Private signer image

payments/Dockerfile.lambda packages contracts/ along with the signing and
shared backend modules. Its build check constructs the order service and
loads validators without signing or contacting AWS. A 422 malformed-request
check alone does not exercise bootstrap.

Build linux/amd64, publish to the existing signer ECR repository and update
only ImageUri on cloudwise-signing-runtime-dev with the immutable digest.
Preserve all other parameters, including FinancialPolicies. A request with
canonical IDs and a deliberately invalid token should reach authentication
and return 401 after bootstrap; it does not validate an authorized purchase.

## Frontend publication

Amplify app d3tefr6tcnw4cr and branch main use manual deployment, without a
GitHub repository connection or automatic build. Build with VITE_DATA_SOURCE=buyer,
the deployed Buyer URL and public Cognito identifiers. Vite embeds these
values in the build; changing a local environment file does not update an
already published artifact. Do not embed tokens or private keys.

Package the contents of frontend/dist so index.html is at the ZIP root.
The authorized publisher creates a deployment, uploads the ZIP to the
provided URL, starts the job and checks job status. Upload URLs must not be
committed. Keep the backend FrontendUrl parameter aligned with the Amplify
origin. Confirm the final artifact publication separately from a PR merge.

## Recovery and acceptance

Two authenticated purchases, delivered plans, human approval, company
isolation and repeated-confirmation idempotency have AWS evidence. Recovery
from lost responses and concurrency also have automated test evidence;
an induced confirmation loss was not demonstrated in the deployed environment.

Before retrying an uncertain purchase, inspect its existing checkout,
authorization claim, submission timestamp and transaction hash/nonce. Verify
settlement independently. Release reservations only through the authorized
flow when the attempt has not consumed signing authorization. Preserve
ambiguous attempts for reconciliation.

A failed stack is not permission to delete data. Inspect its exact identity,
state, retained resources and active runtimes before any separately approved
recovery. Retained KMS keys, funded wallets, financial state and bootstrap
resources are not disposable. Never reuse cleanup instructions from an older
stack attempt against a new stack.

Final delivery still includes the business evaluation, final frontend
publication confirmation, screenshots, demo recording and presentation.
