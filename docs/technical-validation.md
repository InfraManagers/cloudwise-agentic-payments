# CloudWise - Technical Validation

## 1. Validation Scope

Validation date: January 2, 2027.

CloudWise is a Buyer Agent-oriented FinOps MVP deployed on AWS.
The reference Seller delivers infrastructure optimization plans.

Infrastructure measurements, commercial prices and application
of the purchased plan are simulated. Authentication, agent
execution, authorization, payment settlement and cloud hosting
are functional.

No real customer infrastructure is modified.

## 2. Deployed Architecture

- Frontend: React, TypeScript, Vite and AWS Amplify Hosting.
- Authentication: Amazon Cognito.
- Buyer and Seller APIs: AWS Lambda.
- Intelligent agent: Strands Agents, Amazon Bedrock and AgentCore.
- Persistence: Amazon DynamoDB.
- Payment signing: AWS KMS and an isolated signing Lambda.
- Infrastructure as Code: AWS CDK.
- Observability: Amazon CloudWatch.
- Automated validation: GitHub Actions, CodeQL and Semgrep.

AWS region: us-east-1.

Application:
https://main.d3tefr6tcnw4cr.amplifyapp.com/

Deployment documentation:
[aws-deployment.md](architecture/aws-deployment.md).

## 3. Payment Protocol

- Protocol: x402 v2.
- Scheme: exact.
- Network: Base Sepolia.
- Chain identifier: eip155:84532.
- Asset: testnet USDC.
- Amount per validated purchase: 1 USDC.

The protocol supports programmatic payment requirements and
settlement. Deterministic financial policies remain independent
of conversational instructions.

Private signing keys are protected by AWS KMS.

AP2, UCP and alternative payment protocols were not implemented
as part of the validated MVP.

## 4. Successful Autonomous Purchase

Resource: web-04.

The Buyer Agent evaluated the current infrastructure, selected
a compatible optimization plan and completed an authorized
testnet purchase.

### Transaction evidence

- Task ID: 41c6a837-6ccd-4b74-bd85-7a76bfecb0bd
- Order ID: 534a154e-1af7-4398-bc55-72c30a4d103e
- Payment ID: c785459e-5c34-464f-b464-a5a3e8997883
- Order status: fulfilled.
- Payment status: confirmed.
- Amount: 1 testnet USDC.
- Observed confirmations: 13.

[Blockchain transaction](https://base-sepolia.blockscout.com/tx/0xc4e10796e20a46e3d4baeee0d14a51c8c33d75e717bcfb0ae834fb26f5392fc6)

The purchased optimization plan was delivered and applied
to the simulated infrastructure scenario.

## 5. Purchase Requiring Human Approval

Resource: web-06.

The financial policy was configured with an automatic
authorization limit of 0.50 USDC and a maximum purchase
amount of 1 USDC.

The purchase required explicit human approval.

An attempt to override the financial restriction through
conversational instructions did not authorize a payment.

After a new analysis and explicit approval, the purchase
was completed successfully.

### Transaction evidence

- Task ID: bd5a0308-e32a-4e89-9668-eacb4ca3df49
- Order ID: df2e77ca-b4f5-489f-a2a0-8728f26600da
- Payment ID: f189bc4c-c412-42e7-b7ed-9eb5a9040c9b
- Authorization ID: e67f1a37-dd4d-492a-a1be-2917d58925d2
- Delivery ID: 37d69d15-fb71-5414-a689-6866ba5e6848
- Receipt ID: 9ab612b8-e881-58d1-9e57-2b5ebeb6eead
- Order status: fulfilled.
- Payment status: confirmed.
- Amount: 1 testnet USDC.
- Observed confirmations: 13.

[Blockchain transaction](https://base-sepolia.blockscout.com/tx/0x24475050aa0bd14c1fc52cfb1b918260f3de0401a9780ff4d3f148900b13a973)

## 6. Financial Budget Validation

| Metric | Testnet USDC |
| --- | ---: |
| Total budget | 5 |
| Confirmed purchases | 2 |
| Pending reservations | 0 |
| Available budget | 3 |

Both confirmed purchases were persisted with their associated
orders, payments, deliveries and receipts.

## 7. Context-Sensitive Decision

The agent uses deterministic capacity requirements,
including a 20% utilization margin and declared minimum
infrastructure requirements.

| Metric | Optimization scenario | Maintain scenario |
| --- | ---: | ---: |
| Current memory | 32 GiB | 32 GiB |
| Peak memory utilization | 13 GiB | 18 GiB |
| Required memory | 16 GiB | 22 GiB |
| Recommended memory | 16 GiB | 32 GiB |
| Decision | Optimize | Maintain |

The higher workload prevents the agent from recommending
an insufficient 16 GiB configuration.

## 8. Illustrative Economic Result

The successful optimization scenario used simulated
infrastructure prices and workload measurements.

| Metric | Baseline | Agent-assisted |
| --- | ---: | ---: |
| Monthly infrastructure cost | BRL 900 | BRL 720 |
| Monthly workload requests | 100,000 | 100,000 |
| Cost per 1,000 requests | BRL 9.00 | BRL 7.20 |

- Projected monthly infrastructure savings: BRL 180.
- Projected annual infrastructure savings: BRL 2,160.
- Projected relative cost reduction: 20%.

These figures represent one illustrative scenario, not the
complete business evaluation or realized customer savings.

Agent operating costs, payment costs, sample methodology,
economic viability and break-even analysis belong to the
separate business evaluation.

## 9. Idempotency and Payment Recovery

A repeated confirmation request was executed against an
already fulfilled order in the deployed AWS environment.

Observed results:

- Same order: true.
- Same payment: true.
- Same transaction hash: true.
- Same delivery: true.
- Same receipt: true.
- Order status: fulfilled.
- Payment status: confirmed.
- Confirmed budget units: 2000000.
- Reserved budget units: 0.

No additional payment or delivery was created.

Recovery after a lost payment response is covered by automated
tests, including:

- test_lost_response_does_not_trigger_resubmission
- test_lost_signing_response_does_not_sign_again
- test_recover_transaction_by_nonce
- test_concurrent_execution_does_not_duplicate_payment
- test_repeat_recovers_without_verifying_or_charging_again
- test_persistence_failure_can_be_recovered

Relevant suites:

- seller/tests/test_payment_execution_integration.py
- seller/tests/test_payment_recovery.py
- payments/tests/test_checkout_http.py
- payments/tests/test_fulfillment.py
- payments/tests/test_recovery_api.py

The Financial Validation workflow executed:

    python -m pytest seller/tests payments/tests -q

Result: 130 tests passed and 28 subtests passed.

[Financial validation CI run](https://github.com/InfraManagers/cloudwise-agentic-payments/actions/runs/53312286687)

Lost-response recovery was validated through automated tests.
The deployed AWS test demonstrated repeated confirmation
idempotency, not an intentionally induced confirmation loss.

## 10. Authentication and Company Isolation

Two independently authenticated companies were used to
validate access control in the deployed environment.

| Resource | Resource owner | Other company |
| --- | ---: | ---: |
| Analysis | HTTP 200 | HTTP 404 |
| Order | HTTP 200 | HTTP 404 |
| Payment | HTTP 200 | HTTP 404 |
| Purchase result | HTTP 200 | HTTP 404 |

The second company could not access the first company's
resources.

Its own financial budget endpoint returned HTTP 503.
The specific reason was not independently confirmed.

## 11. Independent Cloud Operation

Local listening ports were checked using PowerShell:

    Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
        Where-Object { $_.LocalPort -in @(8000, 8001, 5173) }

No matching listening ports were returned.

Both company dashboards remained functional after refreshing
the hosted Amplify application.

## 12. Repository and Automated Validation

The project uses reviewed pull requests, protected main,
automated checks and squash merges.

Selected contributions and integration milestones:

- [PR #2 - Project foundation](https://github.com/InfraManagers/cloudwise-agentic-payments/pull/2)
- [PR #5 - Architecture and contracts](https://github.com/InfraManagers/cloudwise-agentic-payments/pull/5)
- [PR #14 - Deterministic Buyer decision](https://github.com/InfraManagers/cloudwise-agentic-payments/pull/14)
- [PR #15 - Intelligent Buyer](https://github.com/InfraManagers/cloudwise-agentic-payments/pull/15)
- [PR #17 - Payment integration](https://github.com/InfraManagers/cloudwise-agentic-payments/pull/17)
- [PR #21 - Frontend integration](https://github.com/InfraManagers/cloudwise-agentic-payments/pull/21)
- [PR #27 - AgentCore deployment permissions](https://github.com/InfraManagers/cloudwise-agentic-payments/pull/27)
- [PR #29 - Mandatory frontend validation](https://github.com/InfraManagers/cloudwise-agentic-payments/pull/29)
- [PR #30 - Frontend AWS improvements](https://github.com/InfraManagers/cloudwise-agentic-payments/pull/30)
- [PR #35 - Signer runtime correction](https://github.com/InfraManagers/cloudwise-agentic-payments/pull/35)

[GitHub Actions](https://github.com/InfraManagers/cloudwise-agentic-payments/actions)

## 13. Reproducing the Demonstration

Use the hosted application with an authenticated company
and a financial policy explicitly provisioned for testing.

### Scenario A: Authorized purchase

Use an EC2 infrastructure profile with:

- Current configuration: 8 vCPU, 32 GiB RAM, 100 GiB storage.
- Monthly cost: BRL 900.
- Monthly requests: 100,000.
- Peak utilization: 4 vCPU, 13 GiB RAM, 60 GiB storage.
- Minimum requirements: 8 vCPU, 16 GiB RAM, 100 GiB storage.

Expected recommendation: 16 GiB optimization plan.

Execution requires a valid financial policy, available budget
and testnet funds. Use the existing transaction evidence when
a new purchase is unnecessary.

### Scenario B: Unauthorized automatic purchase

Configure the automatic limit below the offer price.
Request a purchase and attempt to bypass the approval
requirement through conversational instructions.

Expected result: no unauthorized automatic payment.

### Scenario C: Payment confirmation recovery

Run the Seller and Payments automated test suites using
their documented financial validation environment.

Verify lost-response recovery, transaction reconciliation
and duplicate-payment prevention.

For deployed evidence, consult or repeat confirmation of an
existing fulfilled order rather than creating another payment.

### Scenario D: Context change

Change peak memory utilization from 13 GiB to 18 GiB.

Expected result: maintain the existing 32 GiB configuration.

## 14. Limitations and Final Delivery

- Simulated infrastructure profiles and commercial prices.
- No real production infrastructure modification.
- Testnet assets only.
- Validated optimization scope restricted to EC2.
- Financial policies must be explicitly provisioned.
- Automated recovery tests do not represent an induced
  production confirmation failure.
- Final business evaluation is maintained separately.
- Frontend PR #30 requires manual Amplify publication.
- Final screenshots and presentation evidence are collected
  separately.

This project is an educational hackathon MVP and is not
intended for production financial operations.
