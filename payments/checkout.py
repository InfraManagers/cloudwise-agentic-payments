"""Checkout vinculado ao pedido e à autorização persistente."""

import re
from copy import deepcopy
from datetime import UTC, datetime
from uuid import uuid4

from payments.authorization import order_binding
from payments.signature import BUYER


class CheckoutError(Exception):
    def __init__(self, status_code, reason):
        super().__init__(reason)
        self.status_code = status_code
        self.reason = reason


class PaymentCheckoutService:
    def __init__(
        self,
        order_service,
        authorization_service,
        repository,
        *,
        expected_payer=BUYER,
        clock=None,
    ):
        self.orders = order_service
        self.authorizations = authorization_service
        self.repository = repository
        self.expected_payer = expected_payer
        self.clock = clock or (lambda: datetime.now(UTC))

    def _order(self, principal, order_id):
        order = self.orders.get(principal, order_id)
        if (
            order["company_id"] != principal.company_id
            or order["user_id"] != principal.user_id
        ):
            raise CheckoutError(404, "order_not_found")
        return order

    @staticmethod
    def _check_binding(order, checkout):
        if checkout["order_binding"] != order_binding(order):
            raise CheckoutError(409, "order_changed")

    def prepare(self, principal, order_id, authorization_id):
        for _ in range(8):
            order = self._order(principal, order_id)
            existing = self.repository.get_checkout(
                principal.company_id, order_id
            )

            if existing is not None:
                self._check_binding(order, existing)
                if existing["payment"]["authorization_id"] != authorization_id:
                    raise CheckoutError(409, "checkout_authorization_conflict")
                return deepcopy(existing)

            authorization = self.authorizations.validate(
                principal, authorization_id
            )
            if (
                authorization["order_id"] != order_id
                or authorization["company_id"] != principal.company_id
                or authorization["user_id"] != principal.user_id
                or authorization["payment_terms"]
                != order["offer_snapshot"]["payment_terms"]
            ):
                raise CheckoutError(403, "authorization_not_bound_to_order")

            if (
                order["status"] not in {
                    "awaiting_authorization", "awaiting_payment"
                }
                or order["payment_id"] is not None
            ):
                raise CheckoutError(409, "order_already_has_payment")

            payment_id = str(uuid4())
            checkout = {
                "payment": {
                    "payment_id": payment_id,
                    "company_id": principal.company_id,
                    "order_id": order_id,
                    "authorization_id": authorization_id,
                    "payment_terms": deepcopy(authorization["payment_terms"]),
                    "status": "pending",
                    "attempt_id": str(uuid4()),
                    "transaction_hash": None,
                    "created_at": self.clock().isoformat(),
                    "confirmed_at": None,
                },
                "phase": "prepared",
                "order_binding": order_binding(order),
                "authorization_expires_at": authorization["expires_at"],
                "created_by": principal.user_id,
            }
            updated_order = {
                **order,
                "status": "awaiting_payment",
                "payment_id": payment_id,
            }

            if self.repository.save_checkout(
                order, updated_order, None, checkout
            ):
                return deepcopy(checkout)

        raise CheckoutError(409, "concurrent_checkout_retry")

    def get(self, principal, order_id):
        order = self._order(principal, order_id)
        checkout = self.repository.get_checkout(
            principal.company_id, order_id
        )
        if checkout is None:
            raise CheckoutError(404, "checkout_not_found")
        self._check_binding(order, checkout)
        return deepcopy(checkout)

    def _change(self, principal, order_id, operation):
        for _ in range(8):
            order = self._order(principal, order_id)
            checkout = self.repository.get_checkout(
                principal.company_id, order_id
            )
            if checkout is None:
                raise CheckoutError(404, "checkout_not_found")
            self._check_binding(order, checkout)

            new_checkout = deepcopy(checkout)
            new_order = deepcopy(order)
            result, changed = operation(new_checkout, new_order)

            if not changed:
                return deepcopy(result)

            if self.repository.save_checkout(
                order, new_order, checkout, new_checkout
            ):
                return deepcopy(result)

        raise CheckoutError(409, "concurrent_checkout_retry")

    def mark_claimed(self, principal, order_id):
        def operation(checkout, order):
            payment = checkout["payment"]
            claim = self.authorizations.get_claim(
                principal, payment["authorization_id"]
            )
            authorization = claim["authorization"]
            transfer = claim["transfer_authorization"]

            if (
                claim["payment_id"] != payment["payment_id"]
                or authorization["order_id"] != order_id
                or authorization["company_id"] != principal.company_id
                or authorization["user_id"] != principal.user_id
                or authorization["payment_terms"] != payment["payment_terms"]
                or transfer["payer"].lower() != self.expected_payer.lower()
                or transfer["recipient"].lower()
                != payment["payment_terms"]["recipient"].lower()
                or transfer["amount_units"]
                != payment["payment_terms"]["amount_units"]
            ):
                raise CheckoutError(403, "claim_not_bound_to_checkout")

            previous = checkout.get("transfer_authorization")
            if previous is not None:
                if previous != transfer:
                    raise CheckoutError(409, "transfer_authorization_conflict")
                return checkout, False

            if checkout["phase"] != "prepared":
                raise CheckoutError(409, "checkout_state_not_allowed")

            checkout["transfer_authorization"] = deepcopy(transfer)
            checkout["phase"] = "claimed"
            order["status"] = "payment_pending"
            return checkout, True

        return self._change(principal, order_id, operation)

    def begin_submission(self, principal, order_id, nonce):
        """Retorna tentativa e permissão exclusiva para o primeiro envio."""

        def operation(checkout, order):
            transfer = checkout.get("transfer_authorization")
            if (
                transfer is None
                or not isinstance(nonce, str)
                or transfer["nonce"].lower() != nonce.lower()
            ):
                raise CheckoutError(403, "nonce_not_bound_to_checkout")

            if checkout["phase"] in {"submitting", "submitted", "confirmed"}:
                return (checkout, False), False

            if checkout["phase"] != "claimed":
                raise CheckoutError(409, "checkout_state_not_allowed")

            checkout["phase"] = "submitting"
            checkout["submission_started_at"] = self.clock().isoformat()
            return (checkout, True), True

        return self._change(principal, order_id, operation)

    def record_transaction(self, principal, order_id, transaction_hash):
        if (
            not isinstance(transaction_hash, str)
            or not re.fullmatch(r"0x[0-9a-fA-F]{64}", transaction_hash)
        ):
            raise CheckoutError(422, "invalid_transaction_hash")

        transaction_hash = transaction_hash.lower()

        def operation(checkout, order):
            if checkout["phase"] not in {"submitting", "submitted"}:
                raise CheckoutError(409, "checkout_state_not_allowed")

            previous = checkout["payment"]["transaction_hash"]
            if previous is not None:
                if previous.lower() != transaction_hash:
                    raise CheckoutError(409, "transaction_hash_conflict")
                return checkout, False

            checkout["payment"]["transaction_hash"] = transaction_hash
            checkout["phase"] = "submitted"
            return checkout, True

        return self._change(principal, order_id, operation)
