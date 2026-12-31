import base64
import unittest
from unittest.mock import patch

import httpx
from x402.schemas import PaymentPayload, PaymentRequirements, SettleResponse

from payments.signature import BUYER, REDE, SELLER
from payments.tests import test_checkout as checkout_tests
from seller.access import require_principal
from seller.app import app
from seller.checkout_api import get_checkout_service, get_x402_gateway
from seller.orders import Principal

TRANSACTION_HASH = "0x" + "33" * 32


class FakeGateway:
    def __init__(self):
        self.verify_calls = 0
        self.settle_calls = 0
        self.accept = True
        self.timeout = False

    async def verify(self, payload, requirements):
        self.verify_calls += 1
        return self.accept

    async def settle(self, payload, requirements):
        self.settle_calls += 1
        if self.timeout:
            raise httpx.ReadTimeout("Simulated confirmation loss.")
        return SettleResponse(
            success=True,
            network=REDE,
            transaction=TRANSACTION_HASH,
            payer=BUYER,
        )


class CheckoutHTTPTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        checkout_tests.CheckoutTest.setUp(self)
        self.gateway = FakeGateway()
        self.url = (
            f"/orders/{self.order_id}/checkout"
            f"?authorization_id={self.authorization['authorization_id']}"
        )

    def new_service(self):
        return checkout_tests.CheckoutTest.new_service(self)

    def new_checkout(self):
        return checkout_tests.CheckoutTest.new_checkout(self)

    async def request(self, url=None, headers=None, principal=None, auth=True):
        overrides = {
            get_checkout_service: lambda: self.checkout,
            get_x402_gateway: lambda: self.gateway,
        }
        if auth:
            identity = principal or self.principal
            overrides[require_principal] = lambda: identity

        with patch.dict(app.dependency_overrides, overrides):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                return await client.get(
                    url or self.url, headers=headers or {}
                )

    def paid_header(self, quote, different_nonce=False):
        checkout = self.checkout.get(self.principal, self.order_id)
        transfer = {
            "payer": BUYER,
            "recipient": SELLER,
            "amount_units": "1000000",
            "nonce": "0x" + "11" * 32,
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

        requirements = PaymentRequirements.model_validate(
            quote.json()["accepts"][0]
        )
        payload = PaymentPayload(
            x402_version=2,
            accepted=requirements,
            payload={
                "signature": "0x" + "11" * 65,
                "authorization": {
                    "from": BUYER,
                    "to": SELLER,
                    "value": "1000000",
                    "validAfter": "0",
                    "validBefore": str(transfer["valid_before"]),
                    "nonce": (
                        "0x" + "22" * 32
                        if different_nonce else transfer["nonce"]
                    ),
                },
            },
        )
        return {
            "PAYMENT-SIGNATURE": base64.b64encode(
                payload.model_dump_json(by_alias=True).encode()
            ).decode()
        }

    async def test_quote_returns_http_402_without_settlement(self):
        response = await self.request()
        self.assertEqual(response.status_code, 402)
        self.assertIn("payment-required", response.headers)
        self.assertEqual(response.json()["accepts"][0]["amount"], "1000000")
        self.assertEqual(self.gateway.settle_calls, 0)

    async def test_paid_request_is_recorded_and_not_submitted_twice(self):
        quote = await self.request()
        headers = self.paid_header(quote)

        first = await self.request(headers=headers)
        repeated = await self.request(headers=headers)

        self.assertEqual(first.status_code, 202)
        self.assertEqual(first.json()["phase"], "submitted")
        self.assertEqual(first.json()["payment"]["status"], "pending")
        self.assertEqual(
            first.json()["payment"]["transaction_hash"], TRANSACTION_HASH
        )
        self.assertIn("payment-response", first.headers)
        self.assertEqual(repeated.status_code, 202)
        self.assertEqual(self.gateway.settle_calls, 1)

    async def test_wrong_nonce_is_rejected_before_facilitator(self):
        quote = await self.request()
        headers = self.paid_header(quote, different_nonce=True)

        response = await self.request(headers=headers)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.gateway.verify_calls, 0)
        self.assertEqual(self.gateway.settle_calls, 0)

    async def test_malformed_header_is_rejected(self):
        response = await self.request(
            headers={"PAYMENT-SIGNATURE": "invalid"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.gateway.settle_calls, 0)

    async def test_invalid_signature_is_not_settled(self):
        quote = await self.request()
        headers = self.paid_header(quote)
        self.gateway.accept = False

        response = await self.request(headers=headers)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.gateway.settle_calls, 0)

    async def test_lost_response_keeps_attempt_without_another_submission(self):
        quote = await self.request()
        headers = self.paid_header(quote)
        self.gateway.timeout = True

        first = await self.request(headers=headers)
        repeated = await self.request(headers=headers)

        self.assertEqual(first.status_code, 202)
        self.assertTrue(first.json()["requires_reconciliation"])
        self.assertEqual(first.json()["phase"], "submitting")
        self.assertEqual(repeated.status_code, 202)
        self.assertEqual(self.gateway.settle_calls, 1)

    async def test_missing_authentication_integration_is_blocked(self):
        response = await self.request(auth=False)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.gateway.settle_calls, 0)

    async def test_another_user_cannot_access_checkout(self):
        other = Principal(self.principal.company_id, "another-user")
        response = await self.request(principal=other)
        self.assertEqual(response.status_code, 404)

    async def test_payment_status_does_not_initiate_payment(self):
        await self.request()
        response = await self.request(
            url=f"/orders/{self.order_id}/payment"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["phase"], "prepared")
        self.assertEqual(self.gateway.settle_calls, 0)


if __name__ == "__main__":
    unittest.main()
