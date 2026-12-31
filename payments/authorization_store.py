"""Persistência atômica do orçamento e das autorizações por empresa."""

import json
from copy import deepcopy
from threading import Lock

from botocore.exceptions import BotoCoreError, ClientError

from seller.repository import RepositoryUnavailable


class MemoryAuthorizationStore:
    """Implementação usada pelos testes unitários."""

    def __init__(self):
        self._items = {}
        self._lock = Lock()

    def load(self, company_id):
        with self._lock:
            return deepcopy(self._items.get(company_id, (None, None)))

    def save(self, company_id, expected_revision, state):
        with self._lock:
            current_revision, _ = self._items.get(
                company_id, (None, None)
            )
            if current_revision != expected_revision:
                return False
            next_revision = (
                0 if expected_revision is None else expected_revision + 1
            )
            self._items[company_id] = (
                next_revision, deepcopy(state)
            )
            return True


class DynamoAuthorizationStore:
    def __init__(self, client, table_name):
        self._client = client
        self._table = table_name

    @staticmethod
    def _key(company_id):
        return {
            "pk": {
                "S": json.dumps(
                    ["company", company_id],
                    ensure_ascii=True,
                    separators=(",", ":"),
                )
            },
            "sk": {"S": "PAYMENTS_AUTHORIZATION"},
        }

    def load(self, company_id):
        try:
            item = self._client.get_item(
                TableName=self._table,
                Key=self._key(company_id),
                ConsistentRead=True,
            ).get("Item")
        except (BotoCoreError, ClientError) as error:
            raise RepositoryUnavailable(
                "Não foi possível consultar as autorizações."
            ) from error

        if item is None:
            return None, None
        return int(item["revision"]["N"]), json.loads(item["payload"]["S"])

    def save(self, company_id, expected_revision, state):
        payload = json.dumps(
            state,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        if len(payload.encode("utf-8")) > 300_000:
            raise RepositoryUnavailable(
                "Registro de autorizações excede o tamanho suportado."
            )

        next_revision = (
            0 if expected_revision is None else expected_revision + 1
        )
        arguments = {
            "TableName": self._table,
            "Item": {
                **self._key(company_id),
                "revision": {"N": str(next_revision)},
                "payload": {"S": payload},
            },
        }

        if expected_revision is None:
            arguments["ConditionExpression"] = "attribute_not_exists(pk)"
        else:
            arguments.update({
                "ConditionExpression": "#revision = :expected",
                "ExpressionAttributeNames": {"#revision": "revision"},
                "ExpressionAttributeValues": {
                    ":expected": {"N": str(expected_revision)}
                },
            })

        try:
            self._client.put_item(**arguments)
            return True
        except ClientError as error:
            if error.response["Error"]["Code"] == (
                "ConditionalCheckFailedException"
            ):
                return False
            raise RepositoryUnavailable(
                "Não foi possível confirmar a gravação da autorização."
            ) from error
        except BotoCoreError as error:
            raise RepositoryUnavailable(
                "Resultado da gravação indisponível; consulte novamente."
            ) from error
