"""Compra técnica pelo checkout atual, sem expor servidor público."""

import argparse
import asyncio
import base64
import json
import os
from datetime import datetime
from pathlib import Path

import boto3
import httpx
from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from payments.authorization_store import DynamoAuthorizationStore
from payments.check_kms import KEY_ARN, main as check_kms
from payments.checkout import PaymentCheckoutService
from payments.checkout_signing import create_checkout_payload
from payments.policy import FinancialPolicy, PURCHASE_ACTION
from payments.signature import SELLER, ChaveKMS
from payments.signing_authorization import SigningAuthorizationService
from seller.access import require_principal
from seller.catalog import build_catalog
from seller.checkout_api import (
    get_checkout_service,
    get_x402_gateway,
    router,
)
from seller.checkout_repository import DynamoCheckoutRepository
from seller.orders import OrderService, Principal

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = Principal("company-checkout-demo-v1", "operator-checkout-demo")
IDEMPOTENCY_KEY = "technical-checkout-v1"
TABLE = "cloudwise-orders"


def show(checkout):
    if checkout is None:
        print("Nenhuma tentativa registrada.")
        return
    print(json.dumps({
        "order_id": checkout["payment"]["order_id"],
        "payment": checkout["payment"],
        "phase": checkout["phase"],
    }, ensure_ascii=False, indent=2))


async def purchase(orders, repository, db):
    previous = repository.find(IDENTITY.company_id, IDEMPOTENCY_KEY)

    if previous:
        existing = repository.get_checkout(
            IDENTITY.company_id, previous[1]
        )
        if existing and existing["phase"] != "prepared":
            show(existing)
            print("Tentativa existente: nenhum novo pagamento enviado.")
            return

    check_kms()

    request = json.loads(
        (ROOT / "contracts/examples/order-request.json").read_text(
            encoding="utf-8"
        )
    )
    order, _ = orders.create(
        IDENTITY, request, IDEMPOTENCY_KEY
    )
    order_id = order["order_id"]

    # Política limitada a este teste e ao prazo original do pedido.
    policy = FinancialPolicy(
        company_id=IDENTITY.company_id,
        owner_user_id=IDENTITY.user_id,
        version="checkout-demo-v1",
        budget_id="checkout-demo-budget-v1",
        max_purchase_units=1_000_000,
        automatic_limit_units=1_000_000,
        total_budget_units=1_000_000,
        allowed_offer_ids=frozenset({"ec2-16"}),
        allowed_actions=frozenset({PURCHASE_ACTION}),
        allowed_recipients=frozenset({SELLER}),
        valid_from=datetime.fromisoformat(
            order["created_at"].replace("Z", "+00:00")
        ),
        expires_at=datetime.fromisoformat(
            order["expires_at"].replace("Z", "+00:00")
        ),
    )

    def task_access(principal, task_id):
        return principal == IDENTITY and task_id == request["task_id"]

    authorizations = SigningAuthorizationService(
        DynamoAuthorizationStore(db, TABLE),
        load_policy=lambda company_id: (
            policy if company_id == IDENTITY.company_id else None
        ),
        load_order=orders.get,
        can_access_task=task_access,
    )
    authorizations.configure(IDENTITY)
    authorization = authorizations.issue(IDENTITY, order_id)
    authorization_id = authorization["authorization_id"]

    checkout = PaymentCheckoutService(
        orders, authorizations, repository
    )

    # Aplicação exclusiva deste comando. Nenhum servidor é exposto.
    application = FastAPI()
    application.include_router(router)
    application.dependency_overrides[require_principal] = lambda: IDENTITY
    application.dependency_overrides[get_checkout_service] = lambda: checkout

    path = f"/orders/{order_id}/checkout"
    params = {"authorization_id": authorization_id}

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application),
            base_url="http://private-checkout",
            timeout=60,
            follow_redirects=False,
        ) as client:
            quote = await client.get(path, params=params)
            if quote.status_code != 402:
                raise RuntimeError(
                    f"Checkout recusou a cotação: HTTP {quote.status_code}"
                )

            expected_terms = order["offer_snapshot"]["payment_terms"]
            accepts = quote.json().get("accepts", [])
            if len(accepts) != 1:
                raise RuntimeError("Cotação com opções inesperadas.")

            quoted = accepts[0]
            if (
                quoted.get("scheme") != "exact"
                or quoted.get("network") != expected_terms["network"]
                or quoted.get("asset", "").lower()
                != expected_terms["asset"].lower()
                or quoted.get("amount") != expected_terms["amount_units"]
                or quoted.get("payTo", "").lower()
                != expected_terms["recipient"].lower()
            ):
                raise RuntimeError("Cotação diferente do pedido.")

            payload = await run_in_threadpool(
                create_checkout_payload,
                checkout,
                IDENTITY,
                order_id,
                authorization_id,
                lambda: ChaveKMS(None, KEY_ARN),
            )
            header = base64.b64encode(
                payload.model_dump_json(by_alias=True).encode()
            ).decode()

            # Uma única apresentação. Não há repetição automática.
            response = await client.get(
                path,
                params=params,
                headers={"PAYMENT-SIGNATURE": header},
            )
            print("HTTP do checkout:", response.status_code)
            show(checkout.get(IDENTITY, order_id))
            if response.status_code != 202:
                print(
                    "Envio não concluído normalmente. "
                    "Consulte --status; não gere outra cobrança."
                )
    finally:
        gateway = getattr(application.state, "x402_gateway", None)
        if gateway is not None:
            # O processo encerra após esta execução.
            application.dependency_overrides.clear()

    print("Pagamento permanece pendente até verificação independente na rede.")


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--pay", action="store_true")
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

        if args.status:
            previous = repository.find(
                IDENTITY.company_id, IDEMPOTENCY_KEY
            )
            show(
                repository.get_checkout(
                    IDENTITY.company_id, previous[1]
                ) if previous else None
            )
            return

        os.environ["SELLER_ADDRESS"] = SELLER
        offers = {
            offer["offer_id"]: offer for offer in build_catalog()
        }
        orders = OrderService(
            offers,
            can_access_task=lambda principal, task_id: (
                principal == IDENTITY and task_id == "task-alpha-001"
            ),
            repository=repository,
        )
        asyncio.run(purchase(orders, repository, db))
    finally:
        db.close()


if __name__ == "__main__":
    main()
