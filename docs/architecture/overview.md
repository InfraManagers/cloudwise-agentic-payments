# CloudWise - Architecture Overview

## 1. Status

Implemented MVP deployed on AWS and technically validated on 2027-01-02.
See [technical validation](../technical-validation.md) for evidence and limits.

The MVP prioritizes the mandatory hackathon requirements.
Existing Seller implementations and shared contracts must be
preserved unless changes are required for integration or security.

## 2. Objective

CloudWise is an intelligent cloud procurement and FinOps platform
that evaluates existing AWS infrastructure, identifies compatible
optimization opportunities, and purchases personalized optimization
plans within explicit financial authorization.

Infrastructure configurations, workload data, and infrastructure
prices are simulated.

Agent execution, authentication, payment settlement on testnet,
persistence and cloud hosting are functional. Infrastructure changes remain simulated.

## 3. MVP Scope

The initial end-to-end implementation focuses on AWS hosting
optimization using the existing EC2 offer catalog.

The Buyer must be able to:

- Analyze the current infrastructure configuration.
- Evaluate workload utilization and minimum requirements.
- Compare compatible Seller offers.
- Estimate potential infrastructure savings.
- Recommend an adjustment or maintain the current configuration.
- Request additional information when the input is insufficient.
- Purchase an optimization plan when justified and authorized.
- Recover and use the purchased plan to complete the task.
- Explain the decision and its supporting evidence.

Additional services and categories are secondary to completing
the mandatory end-to-end scenarios.

Real infrastructure modifications and cross-cloud migrations
are outside the initial MVP scope.

## 4. Components

### 4.1 Frontend

Technology: React, TypeScript, and Vite.

Responsibilities:

- User authentication through Amazon Cognito.
- Infrastructure assessment input.
- Offer comparison and decision visualization.
- Human approval when required.
- Payment status, delivery, and receipt visualization.
- Business evaluation and KPI presentation.

### 4.2 Buyer Backend

Technology: Python 3.12 and FastAPI.

Responsibilities:

- Authenticated task management.
- User and company isolation.
- Agent execution orchestration.
- Seller and Payments integration.
- Decision and transaction audit records.
- Delivery recovery and task completion.

### 4.3 Intelligent Buyer Agent

Technology: Strands Agents and Amazon Bedrock.

Initial model:

us.anthropic.claude-haiku-4-5-20251001-v1:0

Responsibilities:

- Interpret infrastructure assessment requests.
- Select appropriate tools.
- Compare optimization opportunities.
- Explain recommendations and outcomes.
- Coordinate authorized purchasing workflows.

The model must not directly control credentials, financial limits,
payment recipients, authorization state, or transaction settlement.

### 4.4 Deterministic Decision Engine

Responsibilities:

- Validate infrastructure assessment data.
- Evaluate minimum technical requirements.
- Apply configured capacity safety margins.
- Reject incompatible offers.
- Calculate estimated savings.
- Prevent unnecessary purchases.

Financial calculations use integer monetary units.

Compatibility policies must be aligned with the Seller.

### 4.5 Seller

Technology: Python, FastAPI, and DynamoDB.

The existing Seller implementation is the integration reference.

Responsibilities:

- Publish validated optimization offers.
- Create and retrieve orders.
- Preserve commercial conditions.
- Enforce order idempotency.
- Validate payment evidence.
- Generate and persist purchased optimization plans.
- Provide delivery and receipt recovery.

### 4.6 Payments

Implemented protocol: x402 v2, exact scheme.

Network: Base Sepolia (eip155:84532).

Asset: testnet USDC.

Responsibilities:

- Enforce deterministic financial authorization.
- Validate purchase limits and available budget.
- Validate permitted assets and recipients.
- Enforce human approval when required.
- Protect signing credentials.
- Persist payment attempts.
- Reconcile uncertain payment outcomes.
- Prevent duplicate settlement.
- Provide confirmed transaction evidence.

Checkout, independent settlement verification and delivery were validated
through autonomous and human-approved purchases on AWS.

## 5. Shared Contracts

Existing contracts are maintained under contracts/.

The Buyer consumes the existing Offer, Assessment, OrderRequest,
Order, Authorization, Payment, Delivery, and Receipt definitions.

Contract changes must be coordinated with the responsible
component owners.

BRL infrastructure costs use integer cents.

USDC payment amounts use integer base units serialized as strings.

Infrastructure costs and purchased plan prices are separate values.

## 6. Logical AWS Architecture

- Amplify Hosting serves the static React/Vite frontend through HTTPS.
- Cognito authenticates users through a public app client and SRP.
- Buyer and Seller run in separate Lambda containers with Function URLs.
- Protected application routes validate Cognito access JWTs in Python.
- AgentCore Runtime hosts the Strands agent; Bedrock provides inference.
- DynamoDB stores ownership/tasks and orders/financial state in separate tables.
- Seller delegates signing through synchronous IAM-authorized invocation of a private Lambda.
- Only the private signer uses PaymentRole and the Buyer KMS signing key.
- CloudWatch records operational logs; CloudTrail provides KMS audit evidence.
- CDK manages the platform; CloudFormation templates manage the financial
  infrastructure, signing runtime, deployment access and manual frontend hosting.

The validated application runs without local development services. The
backend entry points are Lambda Function URLs with application authentication.
API Gateway and a JWT authorizer are not part of the deployed topology.

## 7. Local Development

| Component | Local URL |
| --- | --- |
| Seller | http://localhost:8000 |
| Buyer | http://localhost:8001 |
| Frontend | http://localhost:5173 |

The Seller port is preserved to avoid unnecessary changes
to the existing implementation.

## 8. Mandatory Demonstration Scenarios

### Scenario 1 - Authorized Purchase

The Buyer identifies a compatible optimization opportunity,
obtains valid authorization, completes a testnet payment,
retrieves the purchased plan, and uses it to complete the task.

### Scenario 2 - Blocked Purchase

The system rejects an operation that violates financial
authorization, even when the user requests an override.

No payment may be signed or settled for the blocked operation.

### Scenario 3 - Payment Recovery

A payment confirmation response is lost or becomes uncertain.

The system reconciles the existing attempt before allowing
another payment and recovers the purchased resource without
duplicate settlement.

### Additional Decision Scenario

A change in infrastructure utilization changes the recommended
action, including maintaining the current infrastructure
when no justified optimization is available.

## 9. Security Principles

- Deny unauthorized operations by default.
- Derive identity from validated authentication.
- Enforce user and company isolation.
- Keep financial authorization outside model control.
- Never trust model-generated identity or payment terms.
- Protect private keys and credentials.
- Persist financial attempts before irreversible operations.
- Reconcile uncertain outcomes before retrying payments.
- Separate confirmed payment from completed delivery.
- Use only testnet assets for demonstration.

## 10. Business Evaluation

Proposed primary KPI:

Infrastructure cost per 1,000 completed hosting workload requests.

Baseline and optimized results must use equivalent workload
volume and performance requirements.

Evaluation must document sample size, assumptions, baseline,
results, variation, and estimated operating costs.

Infrastructure savings, plan purchase prices, and payment
fees must be reported separately.

## 11. Delivery Priorities

1. Shared contracts and integration boundaries.
2. Buyer foundation and deterministic decision engine.
3. Intelligent agent execution.
4. Authorized payment and Seller integration.
5. AWS deployment and authenticated frontend.
6. Mandatory end-to-end scenarios.
7. Business evaluation and final documentation.

Optional improvements must not delay mandatory requirements.

## 12. Remaining Delivery Work

- Consolidate the business evaluation dataset, methodology, costs and ROI.
- Confirm publication of the final reviewed frontend build.
- Collect final screenshots, demo recording and presentation material.

Integration, authentication, task ownership, durable financial authorization,
private signing, payment confirmation and plan delivery are implemented.
Lost-response and concurrency scenarios have automated evidence; the AWS
exercise demonstrated repeated confirmation of a fulfilled order.

## Architecture History and References

The initial planning baseline was consolidated on 2026-12-30. These documents
now describe the implementation validated on 2027-01-02:

- [Integration Architecture](integration.md)
- [Security Architecture](security.md)
- [AWS Deployment Architecture](aws-deployment.md)
- [Technical validation and limitations](../technical-validation.md)

The implementation reuses the existing x402 v2 and KMS financial components.
