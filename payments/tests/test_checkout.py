import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from uuid import uuid4

from payments.authorization import AuthorizationError
from payments.checkout import CheckoutError, PaymentCheckoutService
from payments.signature import BUYER, SELLER
from payments.signing_authorization import SigningAuthorizationService
from payments.tests import test_authorization as authorization_tests
from seller.checkout_repository import (
    DynamoCheckoutRepository,
    MemoryCheckoutRepository,
)
from seller.orders import OrderService, Principal


class CheckoutTest(unittest.TestCase):
    def setUp(self):
        authorization_tests.AuthorizationTest.setUp(self)

        if hasattr(self.store, "_client"):
            self.repository = DynamoCheckoutRepository(
                self.store._client, "cloudwise-orders"
            )
        else:
            self.repository = MemoryCheckoutRepository()

        self.order_id = str(uuid4())
        order = deepcopy(self.orders["order-1"])
        order["order_id"] = self.order_id
        self.repository.insert(order, "seed-" + self.order_id, "fixture")

        offer = order["offer_snapshot"]
        self.order_service = OrderService(
            {offer["offer_id"]: offer},
            can_access_task=lambda principal, task_id: (
                principal == self.principal and task_id == "task-alpha-001"
            ),
            repository=self.repository,
        )
        self.checkout = self.new_checkout()
        self.authorization = self.service.issue(
            self.principal, self.order_id
        )

    def new_service(self):
        return SigningAuthorizationService(
            self.store,
            load_policy=lambda company_id: self.policy,
            load_order=lambda principal, order_id: (
                self.order_service.get(principal, order_id)
            ),
            can_access_task=lambda principal, task_id: (
                principal == self.principal and task_id == "task-alpha-001"
            ),
            clock=lambda: self.current,
        )

    def new_checkout(self):
        return PaymentCheckoutService(
            self.order_service,
            self.service,
            self.repository,
            clock=lambda: self.current,
        )

    def prepare(self):
        return self.checkout.prepare(
            self.principal,
            self.order_id,
            self.authorization["authorization_id"],
        )

    def claim(self):
        checkout = self.prepare()
        transfer = {
            "payer": BUYER,
            "recipient": SELLER,
            "amount_units": "1000000",
            "nonce": "0x" + uuid4().hex + uuid4().hex,
            "valid_after": 0,
            "valid_before": int(self.current.timestamp()) + 120,
        }
        self.service.claim_for_signing(
            self.principal,
            self.authorization["authorization_id"],
            checkout["payment"]["payment_id"],
            transfer,
            expected_payer=BUYER,
        )
        return self.checkout.mark_claimed(
            self.principal, self.order_id
        )

    def test_prepare_is_idempotent(self):
        first = self.prepare()
        second = self.prepare()
        self.assertEqual(first, second)
        order = self.order_service.get(self.principal, self.order_id)
        self.assertEqual(order["status"], "awaiting_payment")
        self.assertEqual(order["payment_id"], first["payment"]["payment_id"])

    def test_claim_is_linked_to_order(self):
        checkout = self.claim()
        self.assertEqual(checkout["phase"], "claimed")
        order = self.order_service.get(self.principal, self.order_id)
        self.assertEqual(order["status"], "payment_pending")
        self.assertEqual(checkout["payment"]["status"], "pending")

    def test_submission_has_one_winner(self):
        checkout = self.claim()
        nonce = checkout["transfer_authorization"]["nonce"]

        def submit(_):
            _, acquired = self.new_checkout().begin_submission(
                self.principal, self.order_id, nonce
            )
            return acquired

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(submit, [1, 2]))

        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 1)

    def test_changed_nonce_is_rejected(self):
        self.claim()
        with self.assertRaises(CheckoutError):
            self.checkout.begin_submission(
                self.principal, self.order_id, "0x" + "22" * 32
            )

    def test_recording_hash_does_not_confirm_payment(self):
        checkout = self.claim()
        self.checkout.begin_submission(
            self.principal,
            self.order_id,
            checkout["transfer_authorization"]["nonce"],
        )
        transaction_hash = "0x" + "33" * 32

        first = self.checkout.record_transaction(
            self.principal, self.order_id, transaction_hash
        )
        repeated = self.checkout.record_transaction(
            self.principal, self.order_id, transaction_hash
        )

        self.assertEqual(first, repeated)
        self.assertEqual(first["payment"]["status"], "pending")
        self.assertEqual(first["phase"], "submitted")

        with self.assertRaises(CheckoutError):
            self.checkout.record_transaction(
                self.principal, self.order_id, "0x" + "44" * 32
            )

    def test_another_user_cannot_read_checkout(self):
        self.prepare()
        other = Principal(self.principal.company_id, "another-user")
        with self.assertRaises(CheckoutError):
            self.checkout.get(other, self.order_id)

    def test_existing_checkout_cannot_change_authorization(self):
        self.prepare()
        with self.assertRaises(CheckoutError):
            self.checkout.prepare(
                self.principal, self.order_id, "different-authorization"
            )

    def test_concurrent_prepare_returns_same_attempt(self):
        def prepare(_):
            return self.new_checkout().prepare(
                self.principal,
                self.order_id,
                self.authorization["authorization_id"],
            )["payment"]["payment_id"]

        with ThreadPoolExecutor(max_workers=2) as executor:
            identifiers = list(executor.map(prepare, [1, 2]))
        self.assertEqual(len(set(identifiers)), 1)


if __name__ == "__main__":
    unittest.main()
