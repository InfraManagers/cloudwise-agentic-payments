# CloudWise Integration Architecture

## Status

Implemented integration validated on AWS on 2027-01-02.
See [technical validation](../technical-validation.md) for transaction references.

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

AWS entry points are Buyer and Seller Lambda Function URLs. Obtain the
current addresses from the cloudwise-platform stack outputs. The frontend
is hosted at https://main.d3tefr6tcnw4cr.amplifyapp.com/.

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

The implemented capacity headroom is 20 percent, rounded upward and
combined with the declared minimum requirements.

The Buyer may recommend purchasing a plan, maintaining the current
configuration, requesting additional information or rejecting an
incompatible alternative.

## Seller Integration

The existing Seller contracts define the following operations:

- GET /offers
- GET /offers/{offer_id}
- POST /orders
- GET /orders/{order_id}

The authenticated Seller also exposes financial authorization, execution,
confirmation and recovery endpoints. GET /orders/{order_id}/plan returns
the delivery; /receipt returns the receipt and /result returns the combined
persisted result. There is no /delivery endpoint in this implementation.

Order creation must use stable idempotency keys.

## Payments Integration

Buyer uses buyer/adapters/payment_client.py for authenticated HTTP calls to
Seller. Identity comes from the access JWT and persisted ownership data.
Seller checks task access and reconstructs the order intent from the stored
Buyer decision; the caller cannot choose arbitrary payment terms.

The integrated sequence is:

1. Configure the company's operator-controlled budget policy.
2. Create or recover the order with its stable Idempotency-Key.
3. Issue authorization; request explicit owner approval when required.
4. Prepare a persisted payment attempt through POST /orders/{order_id}/execute.
5. Invoke the private signer synchronously with access_token, order_id and
   authorization_id. The signer validates persisted state and atomically
   claims authorization before KMS signing.
6. Process x402 requirements/signature and persist exclusive submission state
   before calling the facilitator. Record the resulting transaction hash.
7. POST /orders/{order_id}/confirm independently verifies the transfer and
   atomically persists financial consumption, fulfilled order, plan and receipt.
8. Retrieve the same result without another signature, settlement or delivery.

The signer has no public HTTP URL. Seller uses PAYMENTS_SIGNING_FUNCTION_ARN
and IAM InvokeFunction access; it has no direct KMS signing permission.
The client does not automatically repeat signing after a timeout.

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

The order begins at awaiting_authorization. Preparing checkout records
awaiting_payment; a claimed signing attempt records payment_pending.
Successful verification and fulfillment persist fulfilled. The schema also
accepts paid, but callers must not depend on observing that intermediate state.

Checkout phases:

prepared -> claimed -> submitting -> submitted -> confirmed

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

## Validation and Remaining Work

Two AWS-hosted purchases completed with confirmed Base Sepolia settlement:
one automatic and one requiring explicit human approval. Plans and receipts
were persisted, and repeated confirmation returned the same result.

Automated suites cover lost responses, nonce-based reconciliation,
concurrent execution and persistence failures. An induced confirmation loss
was not demonstrated on AWS. Existing transaction references and exact test
scope are recorded in [technical validation](../technical-validation.md).

A new company requires an explicitly provisioned policy. The identical
CLOUDWISE_FINANCIAL_POLICIES configuration must be applied to Seller and
signer. Policy changes require a new version and retain the same budget_id
when continuing the existing budget. Confirmed spending and reservations
must be preserved. The authenticated budget configure operation activates
that policy in persistent state; Buyer calls it before preparing a purchase.

Remaining delivery activities are business evaluation, final frontend build
publication confirmation and presentation material.

## Demonstration Scenarios

1. Authorized purchase and consumption of an optimization plan.
2. Deterministic rejection of an unauthorized operation.
3. Recovery after confirmation loss without duplicate payment.

Additional scenario: a change in infrastructure context changes the
recommendation or results in no purchase.
