import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from x402 import x402ClientSync
from x402.mechanisms.evm.exact import register_exact_evm_client
from x402.schemas import PaymentRequired, PaymentRequirements

from payments import wallet
from payments.authorization import AuthorizationError
from payments.authorized_signer import AuthorizedKmsSigner
from payments.signature import REDE, SELLER, USDC
from payments.signing_authorization import SigningAuthorizationService
from payments.tests import test_authorization as authorization_tests


class FakeKey:
    """Chave efêmera de teste; não usa AWS nem é salva em arquivo."""

    def __init__(self):
        self._private = ec.generate_private_key(ec.SECP256K1())
        self.calls = 0

    def chave_publica(self):
        return self._private.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def assinar_digest(self, digest):
        self.calls += 1
        return self._private.sign(
            digest,
            ec.ECDSA(utils.Prehashed(hashes.SHA256())),
        )


class SigningAuthorizationTest(unittest.TestCase):
    def setUp(self):
        authorization_tests.AuthorizationTest.setUp(self)

    def new_service(self):
        return SigningAuthorizationService(
            self.store,
            load_policy=lambda company_id: self.policy,
            load_order=lambda principal, order_id: (
                authorization_tests.deepcopy(self.orders.get(order_id))
            ),
            can_access_task=lambda principal, task_id: (
                principal == self.principal and task_id == "task-alpha-001"
            ),
            clock=lambda: self.current,
        )

    def transfer(self, nonce="11"):
        return {
            "payer": "0x" + "3" * 40,
            "recipient": SELLER,
            "amount_units": "1000000",
            "nonce": "0x" + nonce * 32,
            "valid_after": 0,
            "valid_before": int(self.current.timestamp()) + 120,
        }

    def claim(self, authorization_id, payment_id, transfer=None):
        transfer = transfer or self.transfer()
        return self.service.claim_for_signing(
            self.principal,
            authorization_id,
            payment_id,
            transfer,
            expected_payer="0x" + "3" * 40,
        )

    def create_payload(self, signer):
        client = x402ClientSync()
        register_exact_evm_client(client, signer, networks=REDE)
        requirements = PaymentRequirements(
            scheme="exact",
            network=REDE,
            asset=USDC,
            amount="1000000",
            pay_to=SELLER,
            max_timeout_seconds=120,
            extra={"name": "USDC", "version": "2"},
        )
        return client.create_payment_payload(
            PaymentRequired(accepts=[requirements])
        )

    def signer(self, key, authorization_id, payment_id):
        return AuthorizedKmsSigner(
            key,
            self.service,
            self.principal,
            authorization_id,
            payment_id,
            expected_buyer=wallet.address_from_public_key(key.chave_publica()),
        )

    def test_claim_preserves_reservation_and_blocks_revocation(self):
        authorization = self.service.issue(self.principal, "order-1")
        identifier = authorization["authorization_id"]

        self.claim(identifier, "payment-1")
        claim = self.service.get_claim(self.principal, identifier)

        self.assertEqual(claim["reservation_state"], "claimed")
        self.assertEqual(claim["payment_id"], "payment-1")
        self.assertEqual(
            self.service.budget(self.principal)["reserved_units"], 1_000_000
        )
        with self.assertRaises(AuthorizationError):
            self.service.revoke(self.principal, identifier)

    def test_second_claim_is_blocked(self):
        authorization = self.service.issue(self.principal, "order-1")
        identifier = authorization["authorization_id"]
        self.claim(identifier, "payment-1")

        with self.assertRaises(AuthorizationError):
            self.claim(identifier, "payment-2", self.transfer("22"))

    def test_transfer_conditions_cannot_be_changed(self):
        authorization = self.service.issue(self.principal, "order-1")
        identifier = authorization["authorization_id"]

        cases = [
            {"amount_units": "2000000"},
            {"recipient": "0x" + "4" * 40},
            {"payer": "0x" + "5" * 40},
            {"nonce": "invalid"},
            {"valid_before": int(self.current.timestamp()) + 3600},
        ]
        for index, changes in enumerate(cases):
            with self.subTest(changes=changes):
                transfer = {**self.transfer(), **changes}
                with self.assertRaises(AuthorizationError):
                    self.claim(identifier, f"payment-{index}", transfer)

        with self.assertRaises(AuthorizationError):
            self.service.get_claim(self.principal, identifier)

    def test_concurrent_claims_have_one_winner(self):
        authorization = self.service.issue(self.principal, "order-1")
        identifier = authorization["authorization_id"]

        def attempt(payment_id):
            try:
                self.claim(identifier, payment_id)
                return "claimed"
            except AuthorizationError as error:
                return error.reason

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(
                attempt, ["payment-1", "payment-2"]
            ))

        self.assertEqual(results.count("claimed"), 1)
        self.assertEqual(results.count("signature_already_claimed"), 1)

    def test_signer_records_claim_before_signing(self):
        authorization = self.service.issue(self.principal, "order-1")
        identifier = authorization["authorization_id"]
        key = FakeKey()
        signer = self.signer(key, identifier, "payment-1")

        original_sign = key.assinar_digest

        def checked_sign(digest):
            claim = self.service.get_claim(self.principal, identifier)
            self.assertEqual(claim["reservation_state"], "claimed")
            return original_sign(digest)

        key.assinar_digest = checked_sign
        self.create_payload(signer)
        self.assertEqual(key.calls, 1)

        with self.assertRaises(AuthorizationError):
            self.signer(key, identifier, "payment-2")
        self.assertEqual(key.calls, 1)

    def test_changed_order_prevents_key_signature(self):
        authorization = self.service.issue(self.principal, "order-1")
        key = FakeKey()
        signer = self.signer(
            key, authorization["authorization_id"], "payment-1"
        )

        self.orders["order-1"]["resource_id"] = "changed-resource"

        with self.assertRaises(AuthorizationError):
            self.create_payload(signer)
        self.assertEqual(key.calls, 0)

    def test_pending_human_approval_prevents_key_access(self):
        self.policy = replace(
            self.policy, version="v2", automatic_limit_units=500_000
        )
        self.service.configure(self.principal)
        authorization = self.service.issue(self.principal, "order-1")
        key = FakeKey()

        with self.assertRaises(AuthorizationError):
            self.signer(key, authorization["authorization_id"], "payment-1")
        self.assertEqual(key.calls, 0)


if __name__ == "__main__":
    unittest.main()
