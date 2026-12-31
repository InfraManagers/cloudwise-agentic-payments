import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from payments.checkout import CheckoutError
from payments.fulfillment import FulfillmentService
from payments.tests import test_verification as verification_tests
from payments.verification import PaymentVerificationError
from seller.orders import OrderError, Principal
from seller.repository import RepositoryUnavailable


class FulfillmentTest(unittest.TestCase):
    def setUp(self):
        verification_tests.VerificationTest.setUp(self)
        self.fulfillment = FulfillmentService(
            self.checkout, self.verifier, clock=lambda: self.current
        )

    def prepare(self):
        return verification_tests.VerificationTest.prepare(self)

    def new_service(self):
        return verification_tests.VerificationTest.new_service(self)

    def new_checkout(self):
        return verification_tests.VerificationTest.new_checkout(self)

    def confirm(self):
        return self.fulfillment.confirm(
            self.principal, self.order_id
        )

    def test_valid_payment_persists_delivery_and_budget(self):
        result = self.confirm()

        self.assertEqual(result["order"]["status"], "fulfilled")
        self.assertEqual(result["payment"]["status"], "confirmed")
        self.assertEqual(
            result["receipt"]["delivery_id"],
            result["delivery"]["delivery_id"],
        )
        self.assertEqual(
            result["delivery"]["estimated_monthly_savings_brl_cents"],
            18000,
        )
        budget = self.service.budget(self.principal)
        self.assertEqual(budget["reserved_units"], 0)
        self.assertEqual(budget["confirmed_units"], 1_000_000)

    def test_repeat_recovers_without_verifying_or_charging_again(self):
        first = self.confirm()
        self.verifier.verify = Mock(
            side_effect=AssertionError("Não deveria consultar RPC.")
        )

        self.assertEqual(self.confirm(), first)
        budget = self.service.budget(self.principal)
        self.assertEqual(budget["confirmed_units"], 1_000_000)

    def test_invalid_payment_does_not_release_delivery(self):
        before = self.store.load(self.principal.company_id)
        self.receipt["status"] = 0

        with self.assertRaises(PaymentVerificationError):
            self.confirm()

        self.assertEqual(
            self.store.load(self.principal.company_id), before
        )
        with self.assertRaises(CheckoutError):
            self.fulfillment.get_result(
                self.principal, self.order_id
            )

    def test_persistence_failure_can_be_recovered(self):
        before = self.store.load(self.principal.company_id)
        with patch.object(
            self.fulfillment.store,
            "commit",
            side_effect=RepositoryUnavailable("Simulated failure"),
        ):
            with self.assertRaises(RepositoryUnavailable):
                self.confirm()

        self.assertEqual(
            self.store.load(self.principal.company_id), before
        )
        self.assertEqual(
            self.checkout.get(
                self.principal, self.order_id
            )["phase"],
            "submitted",
        )
        self.assertEqual(
            self.confirm()["payment"]["status"], "confirmed"
        )

    def test_concurrent_confirmations_return_one_delivery(self):
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(
                lambda _: self.confirm(), [1, 2]
            ))

        self.assertEqual(results[0], results[1])
        self.assertEqual(
            self.service.budget(self.principal)["confirmed_units"],
            1_000_000,
        )

    def test_confirmation_between_reads_recovers_existing_delivery(self):
        original_load = self.store.load
        winner = {}

        def load_after_concurrent_confirmation(company_id):
            if not winner:
                winner["started"] = True
                winner["result"] = self.confirm()
            return original_load(company_id)

        with patch.object(
            self.store,
            "load",
            side_effect=load_after_concurrent_confirmation,
        ):
            recovered = self.confirm()

        self.assertEqual(recovered, winner["result"])
        budget = self.service.budget(self.principal)
        self.assertEqual(budget["reserved_units"], 0)
        self.assertEqual(budget["confirmed_units"], 1_000_000)

    def test_new_service_recovers_persisted_result(self):
        original = self.confirm()
        unavailable_verifier = Mock()
        unavailable_verifier.verify.side_effect = AssertionError(
            "Recuperação não deve consultar RPC."
        )
        recovered = FulfillmentService(
            self.new_checkout(), unavailable_verifier
        )
        self.assertEqual(
            recovered.get_result(self.principal, self.order_id),
            original,
        )

    def test_other_company_and_user_cannot_recover_result(self):
        self.confirm()
        identities = [
            Principal("other-company", "other-user"),
            Principal(self.principal.company_id, "other-user"),
        ]
        for identity in identities:
            with self.subTest(identity=identity):
                with self.assertRaises((OrderError, CheckoutError)):
                    self.fulfillment.get_result(
                        identity, self.order_id
                    )


if __name__ == "__main__":
    unittest.main()
