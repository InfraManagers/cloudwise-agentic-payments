"""Integration tests for authenticated and concurrent payment execution."""

import asyncio
import base64
from unittest.mock import Mock, patch

import httpx
from x402.schemas import PaymentPayload

from payments.tests import test_checkout_http as checkout_http
from seller.access import require_principal
from seller.app import app
from seller.authorization_api import get_authorization_service
from seller.orders import Principal
from seller.payment_execution import PaymentExecutionService
from seller.payment_execution_api import get_execution_service


class PaymentExecutionIntegrationTest(
    checkout_http.CheckoutHTTPTest
):
    async def execute_request(self, principal=None, auth=True):
        execution = PaymentExecutionService(
            self.checkout,
            self.gateway,
            Mock(),
        )

        overrides = {
            get_execution_service: lambda: execution,
            get_authorization_service: lambda: self.service,
        }

        if auth:
            overrides[require_principal] = (
                lambda: principal or self.principal
            )

        with patch.dict(app.dependency_overrides, overrides):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                return await client.post(
                    f"/orders/{self.order_id}/execute",
                    json={
                        "authorization_id":
                            self.authorization["authorization_id"],
                    },
                )

    async def prepare_payload(self):
        quote = await self.request()
        self.assertEqual(quote.status_code, 402, quote.text)

        def sign(*args, **kwargs):
            headers = self.paid_header(quote)

            self.checkout.mark_claimed(
                self.principal, self.order_id
            )

            return PaymentPayload.model_validate_json(
                base64.b64decode(headers["PAYMENT-SIGNATURE"])
            )

        return sign


    async def test_execution_submits_only_once(self):
        payload = await self.prepare_payload()

        with patch(
            "seller.payment_execution.create_checkout_payload",
            side_effect=payload,
        ) as signer:
            first = await self.execute_request()
            repeated = await self.execute_request()

        self.assertEqual(first.status_code, 202, first.text)
        self.assertEqual(repeated.status_code, 202)
        self.assertEqual(first.json()["phase"], "submitted")
        self.assertEqual(self.gateway.settle_calls, 1, str(locals().get("results", [])))
        signer.assert_called_once()

    async def test_concurrent_execution_does_not_duplicate_payment(self):
        payload = await self.prepare_payload()

        execution = PaymentExecutionService(
            self.checkout,
            self.gateway,
            Mock(),
        )

        with patch(
            "seller.payment_execution.create_checkout_payload",
            side_effect=payload,
        ):
            results = await asyncio.gather(
                execution.execute(
                    self.principal,
                    self.order_id,
                    self.authorization["authorization_id"],
                ),
                execution.execute(
                    self.principal,
                    self.order_id,
                    self.authorization["authorization_id"],
                ),
                return_exceptions=True,
            )

        self.assertEqual(self.gateway.settle_calls, 1, str(locals().get("results", [])))

        checkout = self.checkout.get(
            self.principal, self.order_id
        )

        self.assertEqual(checkout["phase"], "submitted")
        self.assertTrue(
            any(
                getattr(result, "status_code", None) == 202
                for result in results
            )
        )

    async def test_lost_response_does_not_trigger_resubmission(self):
        payload = await self.prepare_payload()
        self.gateway.timeout = True

        with patch(
            "seller.payment_execution.create_checkout_payload",
            side_effect=payload,
        ) as signer:
            first = await self.execute_request()
            repeated = await self.execute_request()

        self.assertEqual(first.status_code, 202, first.text)
        self.assertEqual(repeated.status_code, 202)
        self.assertEqual(repeated.json()["phase"], "submitting")
        self.assertEqual(self.gateway.settle_calls, 1, str(locals().get("results", [])))
        signer.assert_called_once()

    async def test_execution_requires_authentication(self):
        response = await self.execute_request(auth=False)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.gateway.settle_calls, 0)

    async def test_foreign_company_cannot_execute_payment(self):
        response = await self.execute_request(
            principal=Principal("foreign-company", "foreign-user")
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.gateway.settle_calls, 0)

    async def test_foreign_user_cannot_approve_authorization(self):
        overrides = {
            get_authorization_service: lambda: self.service,
            require_principal: lambda: Principal(
                self.principal.company_id,
                "foreign-user",
            ),
        }

        authorization_id = self.authorization["authorization_id"]
        before = self.store.load(self.principal.company_id)

        with patch.dict(app.dependency_overrides, overrides):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                response = await client.post(
                    f"/authorizations/{authorization_id}/approve"
                )

        self.assertIn(response.status_code, {403, 404})
        self.assertEqual(
            self.store.load(self.principal.company_id),
            before,
        )
        self.assertEqual(self.gateway.settle_calls, 0)
