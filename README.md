
# CloudWise — Agentic Payments

AI-powered cloud procurement and FinOps platform for intelligent
infrastructure optimization, autonomous purchasing, and secure
agentic payments.

## Project Status

Under active development.

Developed by the InfraManagers team for the Agentic Payments Hackathon.

## Overview

CloudWise is a Buyer Agent-oriented platform designed to help
organizations make better cloud infrastructure decisions by combining
artificial intelligence, deterministic business rules, financial
authorization, and secure agentic payments.

The platform focuses on organizations that already operate cloud
infrastructure and need to evaluate opportunities to reduce costs
without compromising technical requirements.

## Problem Statement

Organizations frequently struggle to determine whether their cloud
resources are appropriately sized for their actual workloads.

Overprovisioning, inefficient resource selection, and unnecessary
infrastructure expenses can increase operational costs.

Traditional optimization processes may require manual analysis,
technical expertise, and multiple approval steps.

CloudWise aims to simplify this process through an intelligent,
auditable, and financially controlled Buyer Agent.

## Proposed Solution

The CloudWise Buyer Agent is designed to:

- Analyze existing infrastructure and workload requirements.
- Identify potential optimization opportunities.
- Compare technically compatible alternatives.
- Evaluate infrastructure costs and migration requirements.
- Recommend maintaining, adjusting, replacing, or contracting resources.
- Request additional information when necessary.
- Reject unsuitable or unauthorized operations.
- Purchase eligible services within explicit financial authorization.
- Validate and use the purchased deliverable.
- Explain decisions and maintain an auditable transaction history.

The agent will not be allowed to bypass deterministic financial
or security policies through conversational instructions.

## MVP Scope

The initial MVP will prioritize existing cloud infrastructure
optimization within the same cloud provider.

### Infrastructure Categories

- Compute and hosting: Amazon EC2 and Amazon Lightsail.
- Messaging: Amazon MQ and Amazon SQS.
- Object storage: Amazon S3 storage classes.

Compute and hosting will be prioritized for the initial
end-to-end implementation.

Additional infrastructure categories may be included after
the mandatory requirements are satisfied.

Infrastructure profiles, workloads, and commercial pricing
will use clearly identified simulated data.

The application, agent execution, authorization controls,
payment integration, authentication, and cloud deployment
are intended to be functional.

Real cloud infrastructure migration and production resource
modification are outside the initial MVP scope.

## Planned Architecture

The platform will include the following components:

### Buyer Agent

Responsible for infrastructure analysis, decision-making,
tool orchestration, financial policy integration,
and explainable recommendations.

### Seller Service

A reference supplier responsible for presenting eligible offers,
processing orders, validating payments, and delivering
the contracted digital resource.

### Payment Layer

Responsible for financial authorization, deterministic policy
enforcement, transaction execution, idempotency, reconciliation,
and payment auditability.

### Frontend

Responsible for authenticated user interaction, infrastructure
submission, recommendation visualization, financial approval,
and transaction history.

### AWS Infrastructure

Responsible for application deployment, authentication,
persistence, observability, security, and service integration.

## Technology Stack

| Component | Planned Technology |
| --- | --- |
| Buyer Agent | Python 3.12 |
| Agent Framework | Strands Agents |
| Language Model | Amazon Bedrock |
| Agent Runtime | Amazon Bedrock AgentCore |
| Seller Service | Python, FastAPI |
| Frontend | React, TypeScript, Vite |
| Authentication | Amazon Cognito |
| Persistence | Amazon DynamoDB |
| Infrastructure as Code | AWS CDK, TypeScript |
| Python Testing | Pytest |
| Python Quality | Ruff, Mypy |
| TypeScript Testing | Vitest |
| CI/CD | GitHub Actions |
| Security Analysis | CodeQL, Semgrep |
| Version Control | Git, GitHub |

The proposed payment integration follows the existing shared
Seller contracts:

- Protocol: x402 v2 (exact scheme).
- Network: Base Sepolia (eip155:84532).
- Asset: testnet USDC.

The checkout and settlement mechanisms remain subject to
integration and end-to-end validation.

## Local Service Endpoints

| Component | Local URL |
| --- | --- |
| Seller | http://localhost:8000 |
| Buyer | http://localhost:8001 |
| Frontend | http://localhost:5173 |

For architecture details, see
[Architecture Overview](docs/architecture/overview.md).

For shared integration contracts, see
[Contracts](contracts/README.md).

## Repository Structure

    cloudwise-agentic-payments/
    |-- .github/
    |   `-- workflows/
    |-- buyer/
    |-- seller/
    |-- payments/
    |-- frontend/
    |-- infra/
    |-- contracts/
    |-- evaluation/
    |-- docs/
    |   |-- architecture/
    |   |-- business/
    |   `-- adr/
    |-- scripts/
    |-- .editorconfig
    |-- .env.example
    |-- .gitattributes
    |-- .gitignore
    `-- README.md

## Security and Financial Controls

The platform is designed to implement:

- Authenticated user access and data isolation.
- Explicit financial authorization.
- Deterministic spending limits.
- Authorized recipient validation.
- Human approval when required.
- Authorization expiration.
- Protection of credentials and private keys.
- Idempotent payment operations.
- Transaction reconciliation before payment retries.
- Auditable decisions and transaction records.

Only testnet assets will be used for payment demonstrations.

No real financial assets or production credentials
should be used during development.

## Validation Scenarios

The following scenarios are planned for the final demonstration.

### Scenario 1 — Successful Authorized Purchase

The Buyer Agent analyzes infrastructure requirements,
selects an eligible offer, executes an authorized testnet
payment, receives the contracted resource, and uses it.

### Scenario 2 — Unauthorized Operation

The Buyer Agent attempts an operation that exceeds
the user's authorization or violates a deterministic policy.

The operation must be blocked, even if the user attempts
to override the restriction through conversational instructions.

### Scenario 3 — Payment Confirmation Failure

A payment confirmation becomes unavailable or is interrupted.

The system must reconcile the transaction status before
attempting another payment, preventing duplicate charges.

### Additional Scenario — No Purchase Required

The Buyer Agent determines that the current infrastructure
should be maintained because available alternatives do not
provide sufficient technical or economic benefits.

## Business Evaluation

CloudWise will evaluate its effectiveness by comparing
a baseline infrastructure configuration with an
agent-assisted configuration under equivalent workload
and performance requirements.

The proposed primary KPI is:

**Infrastructure cost per 1,000 completed workload requests.**

The final evaluation will document:

- Evaluation dataset and sample size.
- Baseline methodology.
- Agent-assisted results.
- Technical compatibility and performance constraints.
- Relative cost reduction.
- Operational and payment costs.
- Economic viability and break-even analysis.
- Assumptions and limitations.

## Development Workflow

The repository follows a feature branch workflow.

All changes to the main branch must be submitted through
Pull Requests and reviewed by another team member.

The development process will include automated validation,
security analysis, and documented integration contracts.

## Getting Started

Detailed setup, execution, testing, and deployment
instructions will be added as the components are implemented.

### Initial Prerequisites

- Git
- GitHub CLI
- Python 3.12
- Node.js 24
- npm
- Docker
- AWS CLI

### Clone the Repository

    git clone https://github.com/InfraManagers/cloudwise-agentic-payments.git
    cd cloudwise-agentic-payments

### Environment Configuration

Use `.env.example` as the reference for local configuration.

Never commit real credentials, authentication tokens,
wallet private keys, or environment files containing secrets.

## Team

| Member | Responsibilities |
| --- | --- |
| Heleno | Buyer Agent, Cloud Infrastructure, DevOps |
| Paulo | Frontend, Business Intelligence, Business Evaluation |
| Luis | Payments, Security, Seller Service |

All team members participate in code reviews,
integration decisions, documentation, and final presentation.

## Documentation

Additional documentation will be maintained in:

- `docs/architecture/` — Technical architecture.
- `docs/business/` — Business evaluation and economic analysis.
- `docs/adr/` — Architecture Decision Records.
- `contracts/` — Shared integration contracts.
- `evaluation/` — Evaluation datasets and methodology.

## Disclaimer

CloudWise is an educational hackathon project.

Infrastructure data and commercial pricing used in the MVP
are simulated unless explicitly stated otherwise.

Payment demonstrations are restricted to testnet environments.

The platform is not intended for production financial
operations or autonomous modification of real customer
cloud infrastructure.
