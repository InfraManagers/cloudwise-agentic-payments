"""Primeira compra técnica x402: KMS, testnet e persistência local."""

import argparse
import base64
import json
import logging
import os
import threading
import time
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import boto3
import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from web3 import Web3
from x402 import x402ClientSync
from x402.http import FacilitatorConfig
from x402.schemas import AssetAmount
from x402.http import HTTPFacilitatorClient, PaymentOption
from x402.http.middleware.fastapi import PaymentMiddlewareASGI
from x402.http.types import RouteConfig
from x402.http.x402_http_client import x402HTTPClientSync
from x402.mechanisms.evm.exact import (
    register_exact_evm_client,
    register_exact_evm_server,
)
from x402.server import x402ResourceServer

from payments.budget import Orcamento
from payments.check_kms import KEY_ARN, main as check_kms
from payments.signature import (
    BUYER, REDE, SELLER, USDC,
    AssinadorKMS, ChaveKMS, validar_oferta,
)
from seller.catalog import build_catalog
from seller.orders import OrderService, Principal
from seller.repository import DynamoOrderRepository

ROOT = Path(__file__).resolve().parent.parent
TABLE = "cloudwise-orders"
STATE_KEY = {
    "pk": {"S": "TECHNICAL_TEST#cloudwise-first-x402-v1"},
    "sk": {"S": "PAYMENT#1"},
}
RPC = "https://base-sepolia-rpc.publicnode.com"
PRICE = 1_000_000
PAYMENT_ID = "payment-cloudwise-first-v1"
AUTHORIZATION_ID = "authorization-cloudwise-first-v1"
DELIVERY_ID = "delivery-cloudwise-first-v1"


def pack(value):
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def now():
    return datetime.now(UTC).isoformat()


def read_state(db):
    item = db.get_item(
        TableName=TABLE,
        Key=STATE_KEY,
        ConsistentRead=True,
    ).get("Item")
    return json.loads(item["payload"]["S"]) if item else None


def order_key(order):
    return {
        "pk": {"S": DynamoOrderRepository._partition(order["company_id"])},
        "sk": {"S": "ORDER#" + order["order_id"]},
    }


def save_state(db, new, previous=None, order_change=None):
    put = {
        "TableName": TABLE,
        "Item": {**STATE_KEY, "payload": {"S": pack(new)}},
    }
    if previous is None:
        put["ConditionExpression"] = "attribute_not_exists(pk)"
    else:
        put.update({
            "ConditionExpression": "#p = :old",
            "ExpressionAttributeNames": {"#p": "payload"},
            "ExpressionAttributeValues": {
                ":old": {"S": pack(previous)}
            },
        })

    transaction = [{"Put": put}]

    if order_change is not None:
        old_order, new_order = order_change
        transaction.append({
            "Update": {
                "TableName": TABLE,
                "Key": order_key(old_order),
                "UpdateExpression": "SET #p = :new",
                "ConditionExpression": "#p = :old",
                "ExpressionAttributeNames": {"#p": "payload"},
                "ExpressionAttributeValues": {
                    ":old": {"S": pack(old_order)},
                    ":new": {"S": pack(new_order)},
                },
            }
        })

    db.transact_write_items(
        TransactItems=transaction,
        ClientRequestToken=str(uuid4()),
    )


def make_delivery(order):
    assessment = order["assessment"]
    offer = order["offer_snapshot"]
    current = assessment["current_monthly_cost_brl_cents"]
    proposed = offer["estimated_monthly_cost_brl_cents"]

    return {
        "delivery_id": DELIVERY_ID,
        "company_id": order["company_id"],
        "order_id": order["order_id"],
        "resource_id": order["resource_id"],
        "previous_configuration": assessment["current_configuration"],
        "recommended_configuration": offer["target_configuration"],
        "current_monthly_cost_brl_cents": current,
        "estimated_monthly_cost_brl_cents": proposed,
        "estimated_monthly_savings_brl_cents": current - proposed,
        "assumptions": ["Custos e utilização fictícios para demonstração."],
        "restrictions": assessment["constraints"],
        "required_validations": offer["requirements"],
        "procedures": [
            "Validar compatibilidade e margem de capacidade.",
            "Preparar recuperação e testar em ambiente controlado.",
            "Planejar a alteração aprovada e monitorar o resultado.",
        ],
        "rollback_guidance": (
            "Registrar a configuração anterior e definir sua restauração "
            "antes de executar qualquer alteração real."
        ),
        "generated_at": now(),
    }


def checkout_app(order, delivery, db):
    application = FastAPI()
    path = "/orders/" + order["order_id"] + "/plan"

    facilitator = HTTPFacilitatorClient(
        FacilitatorConfig(url="https://facilitator.payai.network")
    )
    resource_server = x402ResourceServer(facilitator)
    register_exact_evm_server(resource_server, networks=REDE)

    application.add_middleware(
        PaymentMiddlewareASGI,
        server=resource_server,
        routes={
            "GET " + path: RouteConfig(
                accepts=[
                    PaymentOption(
                        scheme="exact",
                        network=REDE,
                        pay_to=SELLER,
                        price=AssetAmount(
                            amount=str(PRICE),
                            asset=USDC,
                            extra={"name": "USDC", "version": "2"},
                        ),
                    )
                ],
                description="Plano personalizado de adequação EC2.",
                mime_type="application/json",
            )
        },
    )

    @application.get(path)
    def paid_plan(request: Request):
        state = read_state(db)
        expected = state.get("transfer_authorization") if state else None

        try:
            raw = request.headers["payment-signature"]
            payment = json.loads(base64.b64decode(raw, validate=True))
            authorization = payment["payload"]["authorization"]
            matches = (
                state["status"] == "pending"
                and state["order_id"] == order["order_id"]
                and expected is not None
                and authorization["nonce"].lower() == expected["nonce"].lower()
                and authorization["from"].lower() == BUYER.lower()
                and authorization["to"].lower() == SELLER.lower()
                and str(authorization["value"]) == str(PRICE)
            )
        except (KeyError, TypeError, ValueError):
            matches = False

        if not matches:
            raise HTTPException(403, "Pagamento não vinculado a este pedido.")

        return delivery

    return application, path


def verify_transfer(web3, transaction_hash, authorization):
    receipt = web3.eth.wait_for_transaction_receipt(
        transaction_hash, timeout=90, poll_latency=2
    )
    if receipt["status"] != 1:
        raise ValueError("Transação não foi concluída com sucesso.")

    payer_topic = bytes.fromhex(BUYER[2:]).rjust(32, b"\x00")
    seller_topic = bytes.fromhex(SELLER[2:]).rjust(32, b"\x00")
    nonce = bytes.fromhex(authorization["nonce"][2:])
    transfer_topic = bytes(Web3.keccak(text="Transfer(address,address,uint256)"))
    used_topic = bytes(Web3.keccak(text="AuthorizationUsed(address,bytes32)"))

    transfer_found = False
    authorization_found = False

    for event in receipt["logs"]:
        if event["address"].lower() != USDC.lower():
            continue

        topics = [bytes(topic) for topic in event["topics"]]
        if (
            len(topics) == 3
            and topics[0] == transfer_topic
            and topics[1] == payer_topic
            and topics[2] == seller_topic
            and int.from_bytes(bytes(event["data"]), "big") == PRICE
        ):
            transfer_found = True

        if (
            len(topics) == 3
            and topics[0] == used_topic
            and topics[1] == payer_topic
            and topics[2] == nonce
        ):
            authorization_found = True

    if not transfer_found or not authorization_found:
        raise ValueError("Recibo não comprova a transferência autorizada.")

    return receipt


def find_transaction(web3, state):
    if state.get("transaction_hash"):
        return state["transaction_hash"]

    authorization = state.get("transfer_authorization")
    if not authorization:
        return None

    start = state["start_block"]
    end = web3.eth.block_number
    if end - start > 20_000:
        raise ValueError("Intervalo exige revisão da reconciliação.")

    topics = [
        Web3.to_hex(Web3.keccak(text="AuthorizationUsed(address,bytes32)")),
        "0x" + BUYER[2:].lower().rjust(64, "0"),
        authorization["nonce"],
    ]
    transactions = set()

    for first in range(start, end + 1, 1000):
        events = web3.eth.get_logs({
            "address": USDC,
            "fromBlock": first,
            "toBlock": min(first + 999, end),
            "topics": topics,
        })
        transactions.update(
            Web3.to_hex(event["transactionHash"]) for event in events
        )

    if len(transactions) > 1:
        raise ValueError("Reconciliação ambígua.")
    return next(iter(transactions), None)


def finish(db, repository, state, web3, transaction_hash):
    chain_receipt = verify_transfer(
        web3, transaction_hash, state["transfer_authorization"]
    )

    order = repository.get(state["company_id"], state["order_id"])
    if (
        order is None
        or order["status"] != "payment_pending"
        or order["payment_id"] != PAYMENT_ID
    ):
        raise ValueError("Estado do pedido incompatível com a confirmação.")

    receipt = {
        "receipt_id": "receipt-cloudwise-first-v1",
        "company_id": order["company_id"],
        "task_id": order["task_id"],
        "order_id": order["order_id"],
        "offer_id": order["offer_snapshot"]["offer_id"],
        "offer_version": order["offer_snapshot"]["version"],
        "authorization_id": AUTHORIZATION_ID,
        "payment_id": PAYMENT_ID,
        "payment_terms": order["offer_snapshot"]["payment_terms"],
        "transaction_hash": Web3.to_hex(chain_receipt["transactionHash"]),
        "confirmed_at": now(),
        "delivery_id": DELIVERY_ID,
        "issued_at": now(),
    }

    completed_order = {
        **order,
        "status": "fulfilled",
        "delivery_id": DELIVERY_ID,
    }
    completed = {
        **state,
        "status": "confirmed",
        "transaction_hash": receipt["transaction_hash"],
        "receipt": receipt,
    }

    save_state(
        db,
        completed,
        previous=state,
        order_change=(order, completed_order),
    )
    return completed


def show_result(state):
    print(json.dumps({
        "status": state["status"],
        "receipt": state.get("receipt"),
        "delivery": state["delivery"] if state["status"] == "confirmed" else None,
        "explorer": (
            "https://base-sepolia.blockscout.com/tx/" + state["transaction_hash"]
            if state.get("transaction_hash") else None
        ),
    }, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pay", action="store_true")
    mode.add_argument("--status", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.ERROR)

    db = boto3.client(
        "dynamodb",
        endpoint_url="http://dynamodb:8000",
        region_name="us-east-1",
        aws_access_key_id="local",
        aws_secret_access_key="local",
    )
    repository = DynamoOrderRepository(db, TABLE)
    state = read_state(db)

    if state and state["status"] == "confirmed":
        show_result(state)
        return

    if args.status and state is None:
        print("Nenhuma tentativa registrada. Nenhum pagamento executado.")
        return

    web3 = Web3(Web3.HTTPProvider(RPC, request_kwargs={"timeout": 30}))
    if web3.eth.chain_id != 84532:
        raise ValueError("Rede RPC incorreta.")

    if state:
        transaction_hash = find_transaction(web3, state)
        if transaction_hash:
            state = finish(db, repository, state, web3, transaction_hash)
            show_result(state)
        else:
            print(
                "Tentativa pendente. Nenhum novo pagamento foi enviado. "
                "Use --status para consultar novamente."
            )
        return

    check_kms()

    balance_abi = [{
        "type": "function",
        "name": "balanceOf",
        "stateMutability": "view",
        "inputs": [{"name": "account", "type": "address"}],
        "outputs": [{"name": "", "type": "uint256"}],
    }]
    token = web3.eth.contract(address=USDC, abi=balance_abi)
    if token.functions.balanceOf(BUYER).call() < PRICE:
        raise ValueError("Saldo de USDC de teste insuficiente.")

    os.environ["SELLER_ADDRESS"] = SELLER
    offers = {offer["offer_id"]: offer for offer in build_catalog()}
    payload = json.loads(
        (ROOT / "contracts/examples/order-request.json").read_text(
            encoding="utf-8"
        )
    )
    principal = Principal("company-technical-demo", "operator-cli")

    service = OrderService(
        offers,
        can_access_task=lambda identity, task_id: (
            identity == principal and task_id == payload["task_id"]
        ),
        repository=repository,
    )
    order, _ = service.create(
        principal, payload, "first-x402-purchase-v1"
    )
    delivery = make_delivery(order)
    application, path = checkout_app(order, delivery, db)

    server = uvicorn.Server(uvicorn.Config(
        application,
        host="127.0.0.1",
        port=8765,
        log_level="critical",
        access_log=False,
    ))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    key = None

    try:
        for _ in range(300):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError("Seller técnico não iniciou.")
            time.sleep(0.1)
        else:
            raise RuntimeError("Seller técnico não ficou pronto.")

        with httpx.Client(timeout=120, follow_redirects=False) as http:
            url = "http://127.0.0.1:8765" + path
            client = x402ClientSync()
            http_client = x402HTTPClientSync(client)

            initial = http.get(url)
            if initial.status_code != 402:
                raise ValueError("Seller não apresentou cobrança HTTP 402.")

            required = http_client.get_payment_required_response(
                initial.headers.get
            )
            if required.x402_version != 2 or len(required.accepts) != 1:
                raise ValueError("Condições x402 inesperadas.")
            validar_oferta(required.accepts[0])

            pending_order = {
                **order,
                "status": "payment_pending",
                "payment_id": PAYMENT_ID,
            }
            state = {
                "status": "pending",
                "company_id": order["company_id"],
                "task_id": order["task_id"],
                "order_id": order["order_id"],
                "payment_id": PAYMENT_ID,
                "authorization_id": AUTHORIZATION_ID,
                "authorized_by": "operator-cli",
                "authorization_method": "explicit --pay",
                "authorized_amount_units": str(PRICE),
                "network": REDE,
                "asset": USDC,
                "payer": BUYER,
                "recipient": SELLER,
                "created_at": now(),
                "start_block": web3.eth.block_number,
                "delivery": delivery,
            }
            save_state(db, state, order_change=(order, pending_order))

            def before_sign(authorization):
                nonlocal state
                updated = {**state, "transfer_authorization": authorization}
                save_state(db, updated, previous=state)
                state = updated

            budget = Orcamento(PRICE)
            key = ChaveKMS(None, KEY_ARN)
            signer = AssinadorKMS(
                key, budget, before_sign=before_sign
            )
            register_exact_evm_client(client, signer, networks=REDE)
            payment = client.create_payment_payload(required)
            headers = http_client.encode_payment_signature_header(payment)

            # Um único envio pago. Falha de transporte não provoca retry.
            paid = http.get(url, headers=headers)
            paid.raise_for_status()

            settlement = http_client.get_payment_settle_response(
                paid.headers.get
            )
            if not settlement.success or settlement.network != REDE:
                raise ValueError("Liquidação não confirmada.")

            transaction_hash = Web3.to_hex(
                Web3.to_bytes(hexstr=settlement.transaction)
            )
            if len(transaction_hash) != 66:
                raise ValueError("Hash de transação inválido.")

            updated = {**state, "transaction_hash": transaction_hash}
            save_state(db, updated, previous=state)
            state = updated

            if paid.json() != delivery:
                raise ValueError("Entrega recebida difere da contratada.")

            completed = finish(
                db, repository, state, web3, transaction_hash
            )
            budget.confirmar(signer.reserva)
            show_result(completed)

    finally:
        if key is not None:
            key.fechar()
        server.should_exit = True
        thread.join(timeout=5)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(json.dumps({
            "status": "requires_review",
            "error_type": type(error).__name__,
            "instruction": (
                "Consulte --status. Não apague a tentativa "
                "nem altere seus identificadores para pagar novamente."
            ),
        }, ensure_ascii=False))
        raise SystemExit(1) from None
