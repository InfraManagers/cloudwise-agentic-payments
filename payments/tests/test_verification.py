import unittest
from copy import deepcopy
from types import SimpleNamespace

from web3 import Web3
from web3.exceptions import TransactionNotFound

from payments.signature import BUYER, SELLER, USDC
from payments.tests import test_checkout as checkout_tests
from payments.verification import (
    EvmPaymentVerifier,
    PaymentVerificationError,
    payment_binding,
)


class VerificationTest(unittest.TestCase):
    def setUp(self):
        checkout_tests.CheckoutTest.setUp(self)
        checkout = checkout_tests.CheckoutTest.claim(self)
        self.checkout.begin_submission(
            self.principal,
            self.order_id,
            checkout["transfer_authorization"]["nonce"],
        )
        self.saved = self.checkout.record_transaction(
            self.principal, self.order_id, "0x" + "33" * 32
        )
        transfer = self.saved["transfer_authorization"]

        def topic(address):
            return bytes.fromhex(address[2:]).rjust(32, b"\x00")

        self.receipt = {
            "status": 1,
            "transactionHash": bytes.fromhex("33" * 32),
            "blockNumber": 100,
            "blockHash": bytes.fromhex("44" * 32),
            "logs": [
                {
                    "address": USDC,
                    "topics": [
                        bytes(Web3.keccak(
                            text="Transfer(address,address,uint256)"
                        )),
                        topic(BUYER),
                        topic(SELLER),
                    ],
                    "data": (1_000_000).to_bytes(32, "big"),
                },
                {
                    "address": USDC,
                    "topics": [
                        bytes(Web3.keccak(
                            text="AuthorizationUsed(address,bytes32)"
                        )),
                        topic(BUYER),
                        bytes.fromhex(transfer["nonce"][2:]),
                    ],
                    "data": b"",
                },
            ],
        }
        self.block = {
            "hash": self.receipt["blockHash"],
            "timestamp": int(self.current.timestamp()) + 10,
        }
        self.eth = SimpleNamespace(
            chain_id=84532,
            block_number=111,
            get_transaction_receipt=lambda value: self.receipt,
            get_block=lambda value: self.block,
        )
        self.verifier = EvmPaymentVerifier(
            SimpleNamespace(eth=self.eth)
        )

    def prepare(self):
        return checkout_tests.CheckoutTest.prepare(self)

    def new_service(self):
        return checkout_tests.CheckoutTest.new_service(self)

    def new_checkout(self):
        return checkout_tests.CheckoutTest.new_checkout(self)

    def verify(self):
        return self.verifier.verify(self.saved)

    def test_valid_payment_produces_bound_evidence(self):
        evidence = self.verify()
        self.assertEqual(
            evidence["payment_binding"], payment_binding(self.saved)
        )
        self.assertEqual(evidence["confirmations"], 12)
        self.assertEqual(self.saved["payment"]["status"], "pending")

    def test_wrong_network_is_rejected(self):
        self.eth.chain_id = 8453
        with self.assertRaises(PaymentVerificationError):
            self.verify()

    def test_failed_transaction_is_rejected(self):
        self.receipt["status"] = 0
        with self.assertRaises(PaymentVerificationError):
            self.verify()

    def test_missing_or_incompatible_events_are_rejected(self):
        original = deepcopy(self.receipt["logs"])
        cases = []
        for index in range(2):
            logs = deepcopy(original)
            logs[index]["address"] = "0x" + "99" * 20
            cases.append(logs)

        logs = deepcopy(original)
        logs[0]["data"] = (2_000_000).to_bytes(32, "big")
        cases.append(logs)

        logs = deepcopy(original)
        logs[0]["topics"][1] = b"\x99" * 32
        cases.append(logs)

        logs = deepcopy(original)
        logs[0]["topics"][2] = b"\x99" * 32
        cases.append(logs)

        logs = deepcopy(original)
        logs[1]["topics"][2] = b"\x99" * 32
        cases.append(logs)

        for logs in cases:
            with self.subTest(logs=logs):
                self.receipt["logs"] = logs
                with self.assertRaises(PaymentVerificationError):
                    self.verify()

    def test_insufficient_confirmations_are_rejected(self):
        self.eth.block_number = 100
        with self.assertRaises(PaymentVerificationError):
            self.verify()

    def test_reorganized_block_is_rejected(self):
        self.block["hash"] = b"\x99" * 32
        with self.assertRaises(PaymentVerificationError):
            self.verify()

    def test_payment_outside_signed_window_is_rejected(self):
        self.block["timestamp"] = (
            self.saved["transfer_authorization"]["valid_before"]
        )
        with self.assertRaises(PaymentVerificationError):
            self.verify()

    def test_missing_transaction_is_rejected(self):
        def missing(value):
            raise TransactionNotFound("not mined")
        self.eth.get_transaction_receipt = missing
        with self.assertRaises(PaymentVerificationError):
            self.verify()


if __name__ == "__main__":
    unittest.main()
