# CloudWise Integration Architecture

## Status

Architecture planning baseline. Implementation and end-to-end validation
are pending.

## Component Boundaries

- Frontend: React, TypeScript and Vite.
- Buyer: Python 3.12, FastAPI, Strands and Amazon Bedrock.
- Seller: Python, FastAPI and DynamoDB.
- Payments: x402 v2, AWS KMS and deterministic financial controls.
- Infrastructure: AWS CDK and existing Payments CloudFormation templates.

## Local Development

| Component | Endpoint |
| --- | --- |
| Buyer | http://localhost:8001 |
| Seller | http://localhost:8000 |
| Frontend | http://localhost:5173 |

Production endpoints will be defined during AWS deployment.

## Shared Contracts

The existing Seller contracts are the integration baseline.

- contracts/offer.schema.json
- contracts/transaction.schema.json
- contracts/examples/offer.json
- contracts/examples/order-request.json
- contracts/seller-payments-v1.md

The Buyer must adapt to these contracts without introducing incompatible
changes unless explicitly agreed by the team.

Both schemas and their existing examples were validated locally using
JSON Schema Draft 2020-12 and an offline reference registry.

## Buyer Decision Engine

The initial MVP focuses on existing AWS EC2 infrastructure.

The Buyer evaluates current configuration, utilization, minimum
requirements, compatibility, constraints and estimated monthly costs.

Technical and financial eligibility must be evaluated deterministically.
The language model interprets user intent, orchestrates tools and explains
decisions.

A proposed capacity headroom of 20 percent remains subject to team
alignment.

The Buyer may recommend purchasing a plan, maintaining the current
configuration, requesting additional information or rejecting an
incompatible alternative.

## Seller Integration

The existing Seller contracts define the following operations:

- GET /offers
- GET /offers/{offer_id}
- POST /orders
- GET /orders/{order_id}

Delivery and receipt retrieval must be integrated with the final Seller
and Payments implementation.

Order creation must use stable idempotency keys.

## Payments Integration

The Buyer will use an adapter to delegate financial operations to
Payments.

Proposed logical operations:

- request_authorization
- execute_payment
- get_payment_status
- reconcile_payment
- get_delivery
- get_receipt

These names describe required capabilities, not implemented interfaces.
The transport and concrete signatures require team agreement.

The Buyer must not implement a second payment execution mechanism.

## Payment Protocol

- Protocol: x402 v2.
- Scheme: exact.
- Network: Base Sepolia.
- Network identifier: eip155:84532.
- Asset: testnet USDC.
- Asset decimals: 6.
- Initial plan price: 1000000 atomic units.
- Facilitator used by the technical prototype: PayAI.
- Signing: AWS KMS.

Infrastructure costs use integer BRL cents. Payment amounts use integer
atomic units represented as strings in shared contracts.

Testnet payment amounts and simulated infrastructure costs must remain
separate.

## Transaction Lifecycle

Nominal order lifecycle:

awaiting_authorization -> awaiting_payment -> payment_pending ->
paid -> fulfilled

Authorization, payment and order states must remain consistent with the
shared contracts.

Pending payments must not be discarded or automatically retried after
a transport timeout.

## Recovery Strategy

Persist the payment attempt and authorization nonce before signing.

When confirmation is lost:

1. Retrieve the existing payment attempt.
2. Check the recorded transaction hash or authorization nonce.
3. Verify the authorized transfer on the blockchain.
4. Persist the confirmed result and make the delivery accessible.
5. Keep unresolved attempts pending or require manual review.

Never initiate another payment solely because a response was lost.

## Existing Technical Evidence

Payments commit 18b632b contains a technical purchase prototype using
AWS KMS, x402 and Base Sepolia.

The committed receipt reports a confirmed payment of one testnet USDC
for the ec2-16 optimization plan.

This evidence has been reviewed locally but has not been independently
verified against the blockchain during this architecture stage.

The technical prototype is not yet the final authenticated,
multi-user integration.

## Remaining Integration Work

- Dynamic task, order, authorization and payment identifiers.
- Authenticated user and company ownership.
- Durable budget enforcement across processes.
- Reusable Payments interface.
- AWS-hosted Seller and Payments runtime.
- Delivery retrieval and consumption by the Buyer.
- Confirmation-loss recovery demonstration.
- Compatible dependency versions and integrated tests.

## Demonstration Scenarios

1. Authorized purchase and consumption of an optimization plan.
2. Deterministic rejection of an unauthorized operation.
3. Recovery after confirmation loss without duplicate payment.

Additional scenario: a change in infrastructure context changes the
recommendation or results in no purchase.
