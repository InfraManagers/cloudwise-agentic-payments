import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
from uuid import uuid4

from fastapi import HTTPException
from x402.schemas import PaymentPayload

from payments.authorization import AuthorizationError
from payments.checkout import CheckoutError
from payments.signing_runtime import SigningRuntime, SigningRuntimeError
from payments.tests import test_checkout as checkout_tests
from payments.tests.test_signing_authorization import FakeKey
from payments.wallet import address_from_public_key
from seller.orders import OrderError, Principal


class SigningRuntimeTest(unittest.TestCase):
    def setUp(self):
        checkout_tests.CheckoutTest.setUp(self)

        self.key = FakeKey()
        self.key.fechar = Mock()
        self.key_factory = Mock(return_value=self.key)
        self.payer = address_from_public_key(
            self.key.chave_publica()
        )
        self.checkout.expected_payer = self.payer

        self.checkout.prepare(
            self.principal,
            self.order_id,
            self.authorization["authorization_id"],
        )

        self.resolve = Mock(return_value=self.principal)
        self.runtime = SigningRuntime(
            self.checkout,
            self.resolve,
            self.key_factory,
            expected_buyer=self.payer,
        )
        self.request = {
            "access_token": "test-token",
            "order_id": self.order_id,
            "authorization_id": self.authorization["authorization_id"],
        }

    def new_service(self):
        return checkout_tests.CheckoutTest.new_service(self)

    def new_checkout(self):
        return checkout_tests.CheckoutTest.new_checkout(self)

    def test_signs_only_persisted_attempt(self):
        result = self.runtime.sign(self.request)
        payload = PaymentPayload.model_validate(result["payload"])
        checkout = self.checkout.get(
            self.principal, self.order_id
        )

        self.resolve.assert_called_once_with("test-token")
        self.assertEqual(checkout["phase"], "claimed")
        self.assertEqual(
            result["payment_id"], checkout["payment"]["payment_id"]
        )
        self.assertEqual(
            payload.payload["authorization"]["nonce"].lower(),
            checkout["transfer_authorization"]["nonce"].lower(),
        )
        self.assertNotIn("test-token", json.dumps(result))
        self.assertEqual(self.key.calls, 1)
        self.key.fechar.assert_called_once()

    def test_financial_and_identity_overrides_are_rejected(self):
        for field in (
            "company_id", "user_id", "amount_units",
            "recipient", "network", "asset", "nonce", "digest",
        ):
            with self.subTest(field=field):
                with self.assertRaises(SigningRuntimeError):
                    self.runtime.sign({
                        **self.request,
                        field: "caller-controlled",
                    })

        self.resolve.assert_not_called()
        self.key_factory.assert_not_called()
        self.assertEqual(self.key.calls, 0)

    def test_invalid_token_prevents_key_access(self):
        self.resolve.side_effect = HTTPException(
            401, "Invalid token."
        )
        with self.assertRaises(HTTPException) as error:
            self.runtime.sign(self.request)

        self.assertEqual(error.exception.status_code, 401)
        self.key_factory.assert_not_called()
        self.assertEqual(self.key.calls, 0)

    def test_foreign_company_and_user_cannot_sign(self):
        identities = [
            Principal("other-company", "other-user"),
            Principal(self.principal.company_id, "other-user"),
        ]
        for identity in identities:
            with self.subTest(identity=identity):
                self.resolve.return_value = identity
                with self.assertRaises((OrderError, CheckoutError)):
                    self.runtime.sign(self.request)

        self.key_factory.assert_not_called()
        self.assertEqual(self.key.calls, 0)

    def test_different_authorization_is_rejected(self):
        with self.assertRaises(SigningRuntimeError):
            self.runtime.sign({
                **self.request,
                "authorization_id": str(uuid4()),
            })

        self.key_factory.assert_not_called()
        self.assertEqual(self.key.calls, 0)

    def test_authorization_rejection_prevents_key_access(self):
        self.service.validate = Mock(
            side_effect=AuthorizationError(403, "approval_required")
        )
        with self.assertRaises(AuthorizationError):
            self.runtime.sign(self.request)

        self.key_factory.assert_not_called()
        self.assertEqual(self.key.calls, 0)

    def test_repeat_does_not_sign_again(self):
        self.runtime.sign(self.request)

        with self.assertRaises(SigningRuntimeError):
            self.runtime.sign(self.request)

        self.key_factory.assert_called_once()
        self.assertEqual(self.key.calls, 1)

    def test_concurrent_requests_have_one_signature(self):
        def attempt(_):
            try:
                self.runtime.sign(self.request)
                return "signed"
            except (AuthorizationError, CheckoutError):
                return "blocked"

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(attempt, [1, 2]))

        self.assertEqual(results.count("signed"), 1)
        self.assertEqual(results.count("blocked"), 1)
        self.assertEqual(self.key.calls, 1)


if __name__ == "__main__":
    unittest.main()
