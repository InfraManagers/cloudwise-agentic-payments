"""Armazenamento de pedidos e chaves de idempotência."""

import json
import os
from copy import deepcopy
from threading import Lock
from time import sleep

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError


class RepositoryUnavailable(Exception):
    """Falha de armazenamento sem conclusão segura para o cliente."""


class MemoryOrderRepository:
    def __init__(self):
        self._orders = {}
        self._keys = {}
        self._lock = Lock()

    def find(self, company_id, idempotency_key):
        with self._lock:
            return self._keys.get((company_id, idempotency_key))

    def get(self, company_id, order_id):
        with self._lock:
            return deepcopy(self._orders.get((company_id, order_id)))

    def insert(self, order, idempotency_key, fingerprint):
        company_id = order["company_id"]
        key = (company_id, idempotency_key)
        order_key = (company_id, order["order_id"])

        with self._lock:
            if key in self._keys or order_key in self._orders:
                return False
            self._orders[order_key] = deepcopy(order)
            self._keys[key] = (fingerprint, order["order_id"])
            return True


class DynamoOrderRepository:
    def __init__(self, client, table_name):
        self._client = client
        self._table = table_name

    @classmethod
    def from_environment(cls):
        table_name = os.environ.get("SELLER_ORDERS_TABLE")
        if not table_name:
            raise RepositoryUnavailable(
                "SELLER_ORDERS_TABLE não configurada."
            )

        client = boto3.client(
            "dynamodb",
            endpoint_url=os.environ.get("DYNAMODB_ENDPOINT_URL"),
            region_name=os.environ.get(
                "AWS_DEFAULT_REGION", "us-east-1"
            ),
            config=Config(
                connect_timeout=3,
                read_timeout=10,
                retries={"mode": "standard", "max_attempts": 3},
            ),
        )
        return cls(client, table_name)

    @staticmethod
    def _partition(company_id):
        return json.dumps(
            ["company", company_id],
            ensure_ascii=True,
            separators=(",", ":"),
        )

    def _read(self, company_id, sort_key):
        try:
            response = self._client.get_item(
                TableName=self._table,
                Key={
                    "pk": {"S": self._partition(company_id)},
                    "sk": {"S": sort_key},
                },
                ConsistentRead=True,
            )
        except (BotoCoreError, ClientError) as error:
            raise RepositoryUnavailable(
                "Não foi possível consultar o armazenamento."
            ) from error

        return response.get("Item")

    def find(self, company_id, idempotency_key):
        item = self._read(company_id, "IDEMPOTENCY#" + idempotency_key)
        if item is None:
            return None
        return item["fingerprint"]["S"], item["order_id"]["S"]

    def get(self, company_id, order_id):
        item = self._read(company_id, "ORDER#" + order_id)
        if item is None:
            return None
        return json.loads(item["payload"]["S"])

    def insert(self, order, idempotency_key, fingerprint):
        partition = self._partition(order["company_id"])
        payload = json.dumps(
            order,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

        # Mantém margem abaixo do limite de tamanho por item do DynamoDB.
        if len(payload.encode("utf-8")) > 300_000:
            raise RepositoryUnavailable(
                "Pedido excede o tamanho suportado pelo armazenamento."
            )

        items = [
            {
                "pk": {"S": partition},
                "sk": {"S": "IDEMPOTENCY#" + idempotency_key},
                "fingerprint": {"S": fingerprint},
                "order_id": {"S": order["order_id"]},
            },
            {
                "pk": {"S": partition},
                "sk": {"S": "ORDER#" + order["order_id"]},
                "payload": {"S": payload},
            },
        ]

        transaction = [
            {
                "Put": {
                    "TableName": self._table,
                    "Item": item,
                    "ConditionExpression": "attribute_not_exists(pk)",
                }
            }
            for item in items
        ]

        for attempt in range(5):
            try:
                self._client.transact_write_items(
                    TransactItems=transaction,
                    ClientRequestToken=order["order_id"],
                )
                return True
            except ClientError as error:
                reasons = {
                    reason.get("Code")
                    for reason in error.response.get(
                        "CancellationReasons", []
                    )
                }

                if "ConditionalCheckFailed" in reasons:
                    return False

                if "TransactionConflict" in reasons and attempt < 4:
                    sleep(0.1 * (2 ** attempt))
                    continue

                raise RepositoryUnavailable(
                    "Não foi possível confirmar a gravação do pedido."
                ) from error
            except BotoCoreError as error:
                raise RepositoryUnavailable(
                    "Resultado da gravação indisponível; consulte "
                    "novamente com a mesma chave de idempotência."
                ) from error
