"""Confirmação atômica de orçamento, pedido e entrega."""

from copy import deepcopy
from uuid import uuid4

from botocore.exceptions import BotoCoreError, ClientError

from payments.authorization import fingerprint
from payments.authorization_store import (
    DynamoAuthorizationStore,
    MemoryAuthorizationStore,
)
from seller.checkout_repository import (
    DynamoCheckoutRepository,
    MemoryCheckoutRepository,
    encode,
)
from seller.repository import RepositoryUnavailable


class FulfillmentStore:
    def __init__(self, repository, authorization_store):
        self.repository = repository
        self.authorizations = authorization_store

        memory = (
            isinstance(repository, MemoryCheckoutRepository)
            and isinstance(authorization_store, MemoryAuthorizationStore)
        )
        dynamo = (
            isinstance(repository, DynamoCheckoutRepository)
            and isinstance(authorization_store, DynamoAuthorizationStore)
            and repository._table == authorization_store._table
            and repository._client is authorization_store._client
        )
        if not memory and not dynamo:
            raise ValueError(
                "Pedido e orçamento devem compartilhar o armazenamento."
            )
        self.memory = memory

    def commit(
        self, old_order, new_order, old_checkout, new_checkout,
        revision, new_state,
    ):
        company_id = old_order["company_id"]
        order_id = old_order["order_id"]
        payment = new_checkout["payment"]
        transfer = new_checkout["transfer_authorization"]

        proof_id = fingerprint({
            "network": payment["payment_terms"]["network"],
            "asset": payment["payment_terms"]["asset"].lower(),
            "payer": transfer["payer"].lower(),
            "nonce": transfer["nonce"].lower(),
        })
        owner = encode({
            "company_id": company_id,
            "order_id": order_id,
            "payment_id": payment["payment_id"],
        })

        if self.memory:
            repository = self.repository
            store = self.authorizations
            key = (company_id, order_id)

            with repository._lock:
                with store._lock:
                    current_revision, _ = store._items.get(
                        company_id, (None, None)
                    )
                    proofs = getattr(
                        repository, "_confirmed_proofs", {}
                    )
                    if (
                        repository._orders.get(key) != old_order
                        or repository._checkouts.get(key) != old_checkout
                        or current_revision != revision
                        or proofs.get(proof_id, owner) != owner
                    ):
                        return False

                    repository._orders[key] = deepcopy(new_order)
                    repository._checkouts[key] = deepcopy(new_checkout)
                    store._items[company_id] = (
                        revision + 1, deepcopy(new_state)
                    )
                    proofs[proof_id] = owner
                    repository._confirmed_proofs = proofs
                    return True

        repository = self.repository
        table = repository._table
        partition = repository._partition(company_id)

        def replace_payload(sort_key, old, new):
            return {"Put": {
                "TableName": table,
                "Item": {
                    "pk": {"S": partition},
                    "sk": {"S": sort_key},
                    "payload": {"S": encode(new)},
                },
                "ConditionExpression": "#payload = :old",
                "ExpressionAttributeNames": {"#payload": "payload"},
                "ExpressionAttributeValues": {
                    ":old": {"S": encode(old)}
                },
            }}

        transaction = [
            replace_payload(
                "ORDER#" + order_id, old_order, new_order
            ),
            replace_payload(
                "CHECKOUT#" + order_id, old_checkout, new_checkout
            ),
            {"Put": {
                "TableName": table,
                "Item": {
                    **self.authorizations._key(company_id),
                    "revision": {"N": str(revision + 1)},
                    "payload": {"S": encode(new_state)},
                },
                "ConditionExpression": "#revision = :old",
                "ExpressionAttributeNames": {"#revision": "revision"},
                "ExpressionAttributeValues": {
                    ":old": {"N": str(revision)}
                },
            }},
            {"Put": {
                "TableName": table,
                "Item": {
                    "pk": {"S": "CONFIRMED_PAYMENT#" + proof_id},
                    "sk": {"S": "OWNER"},
                    "payload": {"S": owner},
                },
                "ConditionExpression": (
                    "attribute_not_exists(pk) OR #payload = :owner"
                ),
                "ExpressionAttributeNames": {"#payload": "payload"},
                "ExpressionAttributeValues": {
                    ":owner": {"S": owner}
                },
            }},
        ]

        try:
            repository._client.transact_write_items(
                TransactItems=transaction,
                ClientRequestToken=str(uuid4()),
            )
            return True
        except ClientError as error:
            reasons = {
                item.get("Code")
                for item in error.response.get("CancellationReasons", [])
            }
            if (
                reasons & {"ConditionalCheckFailed", "TransactionConflict"}
                or error.response["Error"]["Code"]
                == "TransactionConflictException"
            ):
                return False
            raise RepositoryUnavailable(
                "Não foi possível confirmar a entrega."
            ) from error
        except BotoCoreError as error:
            raise RepositoryUnavailable(
                "Resultado incerto; consulte o pedido antes de repetir."
            ) from error
