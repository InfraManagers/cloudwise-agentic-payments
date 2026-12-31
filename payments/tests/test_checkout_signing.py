import unittest
from unittest.mock import Mock

from payments.checkout import CheckoutError
from payments.checkout_signing import create_checkout_payload
from payments.tests import test_checkout as checkout_tests
from payments.tests.test_signing_authorization import FakeKey
from payments.wallet import address_from_public_key


class CheckoutSigningTest(unittest.TestCase):
    def setUp(self):
        checkout_tests.CheckoutTest.setUp(self)
        self.key = FakeKey()
        self.key.fechar = Mock()
        self.key_factory = Mock(return_value=self.key)
        self.payer = address_from_public_key(
            self.key.chave_publica()
        )
        self.checkout.expected_payer = self.payer

    def new_service(self):
        return checkout_tests.CheckoutTest.new_service(self)

    def new_checkout(self):
        return checkout_tests.CheckoutTest.new_checkout(self)

    def sign(self):
        return create_checkout_payload(
            self.checkout,
            self.principal,
            self.order_id,
            self.authorization["authorization_id"],
            self.key_factory,
            expected_buyer=self.payer,
        )

    def test_signature_is_bound_to_persisted_attempt(self):
        payload = self.sign()
        checkout = self.checkout.get(
            self.principal, self.order_id
        )
        claim = self.service.get_claim(
            self.principal,
            self.authorization["authorization_id"],
        )

        self.assertEqual(checkout["phase"], "claimed")
        self.assertEqual(
            claim["payment_id"],
            checkout["payment"]["payment_id"],
        )
        self.assertEqual(
            payload.payload["authorization"]["nonce"].lower(),
            checkout["transfer_authorization"]["nonce"].lower(),
        )
        self.assertEqual(self.key.calls, 1)
        self.key.fechar.assert_called_once()

    def test_repeat_does_not_open_key_or_sign_again(self):
        self.sign()

        with self.assertRaises(CheckoutError):
            self.sign()

        self.key_factory.assert_called_once()
        self.assertEqual(self.key.calls, 1)


if __name__ == "__main__":
    unittest.main()
