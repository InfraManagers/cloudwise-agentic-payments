"""Persistência atômica do pedido e de sua tentativa de pagamento."""

import json
from copy import deepcopy
from uuid import uuid4

from botocore.exceptions import BotoCoreError, ClientError

from seller.repository import (
    DynamoOrderRepository,
    MemoryOrderRepository,
    RepositoryUnavailable,
)


def encode(value):
    text = json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    if len(text.encode("utf-8")) > 300_000:
        raise RepositoryUnavailable("Registro de checkout muito grande.")
    return text


class MemoryCheckoutRepository(MemoryOrderRepository):
    def __init__(self):
        super().__init__()
        self._checkouts = {}

    def get_checkout(self, company_id, order_id):
        with self._lock:
            return deepcopy(self._checkouts.get((company_id, order_id)))

    def save_checkout(
        self, old_order, new_order, old_checkout, new_checkout
    ):
        key = (old_order["company_id"], old_order["order_id"])

        with self._lock:
            if self._orders.get(key) != old_order:
                return False
            if self._checkouts.get(key) != old_checkout:
                return False

            self._orders[key] = deepcopy(new_order)
            self._checkouts[key] = deepcopy(new_checkout)
            return True


class DynamoCheckoutRepository(DynamoOrderRepository):
    def get_checkout(self, company_id, order_id):
        item = self._read(company_id, "CHECKOUT#" + order_id)
        return json.loads(item["payload"]["S"]) if item else None

    def save_checkout(
        self, old_order, new_order, old_checkout, new_checkout
    ):
        partition = self._partition(old_order["company_id"])
        order_id = old_order["order_id"]

        checkout_put = {
            "TableName": self._table,
            "Item": {
                "pk": {"S": partition},
                "sk": {"S": "CHECKOUT#" + order_id},
                "payload": {"S": encode(new_checkout)},
            },
        }

        if old_checkout is None:
            checkout_put["ConditionExpression"] = "attribute_not_exists(pk)"
        else:
            checkout_put.update({
                "ConditionExpression": "#payload = :old",
                "ExpressionAttributeNames": {"#payload": "payload"},
                "ExpressionAttributeValues": {
                    ":old": {"S": encode(old_checkout)}
                },
            })

        transaction = [
            {"Put": checkout_put},
            {
                "Update": {
                    "TableName": self._table,
                    "Key": {
                        "pk": {"S": partition},
                        "sk": {"S": "ORDER#" + order_id},
                    },
                    "UpdateExpression": "SET #payload = :new",
                    "ConditionExpression": "#payload = :old",
                    "ExpressionAttributeNames": {"#payload": "payload"},
                    "ExpressionAttributeValues": {
                        ":old": {"S": encode(old_order)},
                        ":new": {"S": encode(new_order)},
                    },
                }
            },
        ]

        try:
            self._client.transact_write_items(
                TransactItems=transaction,
                ClientRequestToken=str(uuid4()),
            )
            return True
        except ClientError as error:
            reasons = {
                item.get("Code")
                for item in error.response.get("CancellationReasons", [])
            }
            if reasons & {"ConditionalCheckFailed", "TransactionConflict"}:
                return False
            raise RepositoryUnavailable(
                "Não foi possível confirmar o checkout."
            ) from error
        except BotoCoreError as error:
            raise RepositoryUnavailable(
                "Resultado do checkout incerto; consulte a tentativa existente."
            ) from error
