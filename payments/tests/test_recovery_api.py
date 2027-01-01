import unittest
from unittest.mock import Mock, patch

import httpx
from web3.exceptions import Web3Exception

from payments.tests import test_fulfillment as fulfillment_tests
from seller.access import require_principal
from seller.app import app
from seller.checkout_api import get_checkout_service, get_x402_gateway
from seller.orders import Principal
from seller.recovery_api import get_fulfillment_service


class RecoveryAPITest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fulfillment_tests.FulfillmentTest.setUp(self)
        self.gateway = Mock()

    def prepare(self):
        return fulfillment_tests.FulfillmentTest.prepare(self)

    def new_service(self):
        return fulfillment_tests.FulfillmentTest.new_service(self)

    def new_checkout(self):
        return fulfillment_tests.FulfillmentTest.new_checkout(self)

    async def request(
        self, suffix, *, method="GET", principal=None, authenticated=True
    ):
        overrides = {
            get_fulfillment_service: lambda: self.fulfillment,
            get_checkout_service: lambda: self.checkout,
            get_x402_gateway: lambda: self.gateway,
        }
        if authenticated:
            identity = principal or self.principal
            overrides[require_principal] = lambda: identity

        with patch.dict(app.dependency_overrides, overrides):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                return await client.request(
                    method,
                    f"/orders/{self.order_id}/{suffix}",
                )

    async def test_confirm_and_recover_same_result(self):
        first = await self.request("confirm", method="POST")
        self.assertEqual(first.status_code, 200)
        result = first.json()
        self.assertEqual(result["order"]["status"], "fulfilled")

        self.verifier.verify = Mock(
            side_effect=AssertionError("Recuperação não consulta RPC.")
        )

        repeated = await self.request("confirm", method="POST")
        self.assertEqual(repeated.json(), result)

        for suffix, expected in (
            ("result", result),
            ("plan", result["delivery"]),
            ("receipt", result["receipt"]),
        ):
            response = await self.request(suffix)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), expected)
            self.assertEqual(
                response.headers["cache-control"], "no-store"
            )

        audit = await self.request("audit")
        self.assertEqual(audit.status_code, 200)
        self.assertEqual(
            audit.json()["transaction_hash"],
            result["payment"]["transaction_hash"],
        )
        self.assertEqual(audit.json()["events"], result["audit"])
        self.gateway.settle.assert_not_called()

    async def test_pending_payment_does_not_expose_delivery(self):
        for suffix in ("result", "plan", "receipt", "audit"):
            response = await self.request(suffix)
            self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.service.budget(self.principal)["reserved_units"],
            1_000_000,
        )

    async def test_other_company_and_user_are_blocked(self):
        self.fulfillment.confirm(self.principal, self.order_id)
        identities = [
            Principal("other-company", "other-user"),
            Principal(self.principal.company_id, "other-user"),
        ]
        for identity in identities:
            for suffix in ("result", "plan", "receipt", "audit"):
                response = await self.request(
                    suffix, principal=identity
                )
                self.assertEqual(response.status_code, 404)

            response = await self.request(
                "confirm", method="POST", principal=identity
            )
            self.assertEqual(response.status_code, 404)

    async def test_rpc_failure_preserves_pending_payment(self):
        self.verifier.verify = Mock(
            side_effect=Web3Exception("RPC unavailable")
        )
        response = await self.request("confirm", method="POST")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            self.checkout.get(
                self.principal, self.order_id
            )["phase"],
            "submitted",
        )
        self.assertEqual(
            self.service.budget(self.principal)["confirmed_units"], 0
        )

    async def test_confirmed_checkout_does_not_request_payment_again(self):
        self.fulfillment.confirm(self.principal, self.order_id)
        identifier = self.authorization["authorization_id"]
        response = await self.request(
            f"checkout?authorization_id={identifier}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["payment"]["status"], "confirmed"
        )
        self.gateway.verify.assert_not_called()
        self.gateway.settle.assert_not_called()

    async def test_missing_authentication_integration_is_blocked(self):
        response = await self.request(
            "result", authenticated=False
        )
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
