"""Confirma ou recupera a compra técnica existente, sem assinar ou pagar."""

import argparse
import json

import boto3
from web3 import Web3

from payments.authorization_store import DynamoAuthorizationStore
from payments.checkout import PaymentCheckoutService
from payments.checkout_demo import IDENTITY, IDEMPOTENCY_KEY, TABLE
from payments.fulfillment import FulfillmentService
from payments.signing_authorization import SigningAuthorizationService
from payments.verification import EvmPaymentVerifier
from seller.checkout_repository import DynamoCheckoutRepository
from seller.orders import OrderService

RPC = "https://base-sepolia-rpc.publicnode.com"


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--confirm", action="store_true")
    mode.add_argument("--result", action="store_true")
    args = parser.parse_args()

    db = boto3.client(
        "dynamodb",
        endpoint_url="http://dynamodb:8000",
        region_name="us-east-1",
        aws_access_key_id="local",
        aws_secret_access_key="local",
    )
    try:
        repository = DynamoCheckoutRepository(db, TABLE)
        previous = repository.find(
            IDENTITY.company_id, IDEMPOTENCY_KEY
        )
        if previous is None:
            raise SystemExit("Compra técnica não encontrada.")

        order_id = previous[1]
        order = repository.get(IDENTITY.company_id, order_id)
        if order is None:
            raise SystemExit("Pedido não encontrado.")

        orders = OrderService(
            {order["offer_snapshot"]["offer_id"]: order["offer_snapshot"]},
            can_access_task=lambda principal, task_id: False,
            repository=repository,
        )

        # Recupera somente a autorização já persistida.
        # Não configura política nem emite nova autorização.
        authorizations = SigningAuthorizationService(
            DynamoAuthorizationStore(db, TABLE),
            load_policy=lambda company_id: None,
            load_order=orders.get,
            can_access_task=lambda principal, task_id: False,
        )
        checkout = PaymentCheckoutService(
            orders, authorizations, repository
        )

        verifier = None
        if args.confirm:
            verifier = EvmPaymentVerifier(Web3(
                Web3.HTTPProvider(
                    RPC, request_kwargs={"timeout": 30}
                )
            ))

        service = FulfillmentService(checkout, verifier)
        result = (
            service.confirm(IDENTITY, order_id)
            if args.confirm
            else service.get_result(IDENTITY, order_id)
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
