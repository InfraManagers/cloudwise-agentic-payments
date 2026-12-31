
# Contributing to CloudWise

This document defines the development workflow,
engineering standards, and contribution guidelines
for the InfraManagers team.

## 1. Development Principles

- Prioritize mandatory hackathon requirements.
- Keep implementations simple, secure, and maintainable.
- Avoid unnecessary dependencies and overengineering.
- Maintain clear integration contracts.
- Validate changes before requesting a review.
- Document relevant technical decisions.
- Never compromise financial or security controls
  to accelerate development.

## 2. Team Responsibilities

| Member | Primary Responsibility | Directories |
| --- | --- | --- |
| Heleno | Buyer Agent, Cloud, DevOps | buyer/, infra/, .github/ |
| Paulo | Frontend, BI, Business Evaluation | frontend/, evaluation/, docs/business/ |
| Luis | Payments, Security, Seller | payments/, seller/ |

The following directories are shared:

- contracts/
- docs/architecture/
- docs/adr/
- scripts/

Changes affecting another component must be
communicated to the responsible team member.

## 3. Branch Strategy

The main branch is protected and must remain stable.

Direct pushes to main are prohibited.

Development must take place in short-lived branches.

### Branch Naming

| Prefix | Purpose |
| --- | --- |
| feature/ | New functionality |
| fix/ | Bug fixes |
| refactor/ | Internal code improvements |
| test/ | Test improvements |
| docs/ | Documentation |
| chore/ | Maintenance and configuration |
| security/ | Security improvements |

Examples:

- feature/buyer-foundation
- feature/seller-catalog
- feature/payment-authorization
- feature/frontend-foundation
- feature/aws-infrastructure
- fix/payment-reconciliation
- docs/integration-contracts

## 4. Development Workflow

Before starting a new task, synchronize the local
main branch:

    git switch main
    git fetch origin --prune
    git pull --ff-only origin main

Create a dedicated branch:

    git switch -c feature/task-name

Publish the branch:

    git push -u origin feature/task-name

Implement the changes, execute the relevant tests,
and review the changes before committing.

    git status
    git diff
    git diff --check

Stage only the intended files:

    git add <files>

Commit and push the changes:

    git commit -m "feat(scope): describe the change"
    git push

Open a Pull Request targeting main.

Do not merge changes until the required reviews
and automated checks have been completed.

## 5. Commit Convention

Use Conventional Commits.

Format:

    type(scope): short description

Supported types:

| Type | Purpose |
| --- | --- |
| feat | New functionality |
| fix | Bug fix |
| docs | Documentation |
| test | Automated tests |
| refactor | Code restructuring |
| chore | Maintenance |
| ci | CI/CD configuration |
| build | Build and dependency changes |
| perf | Performance improvements |

Examples:

    feat(buyer): implement infrastructure analysis
    feat(seller): add cloud service catalog
    feat(payments): enforce authorization limits
    feat(frontend): add recommendation dashboard
    fix(payments): prevent duplicate transactions
    test(buyer): validate resource compatibility
    ci(repository): configure validation workflow
    docs(architecture): define integration contracts

Commit messages should be written in English.

Each commit should represent a coherent change.

## 6. Pull Request Requirements

Every Pull Request must:

- Target the main branch.
- Describe the purpose and scope of the changes.
- Identify affected components.
- Include relevant validation results.
- Document changes to integration contracts.
- Identify security or financial implications.
- Receive at least one approval from another team member.
- Resolve all review conversations.
- Pass all configured required status checks.

New reviewable changes require renewed approval
according to the repository ruleset.

Pull Requests must use squash merging.

## 7. Code Quality

### Python

The Buyer Agent will use:

- Python 3.12
- Ruff for formatting and linting
- Mypy for static type checking
- Pytest for automated testing

Planned validation commands:

    python -m ruff format --check .
    python -m ruff check .
    python -m mypy .
    python -m pytest

### TypeScript

TypeScript components will use:

- TypeScript strict mode
- ESLint
- Prettier
- Vitest or an appropriate automated test framework

Planned validation commands:

    npm run lint
    npm run format:check
    npm run typecheck
    npm test

Component-specific commands will be documented
when the corresponding packages are initialized.

## 8. Testing Requirements

Automated tests must cover critical behavior,
especially:

- Infrastructure compatibility validation.
- Decision-making business rules.
- Financial authorization limits.
- Authorized recipient validation.
- Unauthorized operation rejection.
- Payment idempotency.
- Transaction reconciliation.
- Seller failures and unavailable services.
- Authentication and user data isolation.
- Integration contract validation.

External services may be mocked in automated tests
when appropriate.

Mocked tests do not replace the required
end-to-end testnet payment demonstration.

Coverage should support meaningful validation
rather than serve as the sole measure of quality.

## 9. Integration Contracts

Shared interfaces must be documented in contracts/.

Changes to shared contracts must be coordinated
with affected team members before implementation.

Contracts should define:

- Request and response structures.
- Required and optional fields.
- Data types and validation constraints.
- Error responses.
- Financial amount representation.
- Transaction identifiers.
- Authentication requirements.
- Relevant lifecycle states.

Breaking changes must be explicitly documented.

## 10. Security Requirements

Never commit:

- AWS access keys.
- Authentication tokens.
- Wallet private keys or seed phrases.
- Real environment configuration files.
- Production credentials.
- Sensitive customer information.

Use environment variables, IAM roles, and
appropriate secret management mechanisms.

Apply least-privilege access policies.

Do not expose sensitive information in logs,
screenshots, test fixtures, or documentation.

Report suspected credential exposure immediately
and revoke or rotate affected credentials.

## 11. Financial Safety

All payment demonstrations must use testnet assets.

Financial authorization must be enforced through
deterministic application logic.

The language model must not be able to:

- Increase an authorized spending limit.
- Modify authorization policies.
- Bypass required human approval.
- Change an authorized payment recipient.
- Execute payments outside the permitted scope.

Payment retries must reconcile existing transaction
states before initiating another financial operation.

Financial amounts must use exact representations
appropriate to the selected payment protocol.

Do not use floating-point arithmetic for
authoritative payment calculations.

## 12. AWS Infrastructure

Infrastructure must be managed through
Infrastructure as Code whenever applicable.

Cloud resources must follow:

- Least-privilege IAM permissions.
- Environment-specific configuration.
- Secure authentication.
- User data isolation.
- Appropriate logging and observability.
- Cost-conscious resource selection.

Avoid manual infrastructure changes that introduce
undocumented differences from the CDK configuration.

Coordinate shared AWS resource changes with the team.

## 13. Documentation

Update the relevant documentation whenever changes
affect architecture, configuration, integration,
security, or execution instructions.

Use Architecture Decision Records for significant
technical decisions.

Document simulated data and assumptions clearly.

Do not describe unimplemented functionality
as completed.

## 14. Evidence and Final Delivery

Preserve references to:

- Pull Requests and peer reviews.
- Automated test results.
- Security analysis results.
- AWS deployment validation.
- Functional demonstration scenarios.
- Confirmed testnet transactions.
- KPI and economic evaluation results.

Final evidence will be collected and organized
before the hackathon presentation.

Sensitive information must be removed or redacted
before publishing any evidence.

## 15. Definition of Done

A task is considered complete when:

- Its agreed requirements are implemented.
- Relevant automated tests pass.
- Code quality checks pass.
- Security implications have been addressed.
- Integration contracts are respected.
- Documentation is updated when necessary.
- The Pull Request has been reviewed and approved.
- Required status checks have passed.
- Changes have been merged into main.
- The resulting main branch remains stable.
