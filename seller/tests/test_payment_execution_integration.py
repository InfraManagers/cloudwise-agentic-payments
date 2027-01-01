"""Execução autenticada com assinatura remota e envio exclusivo."""

import asyncio
import base64
from unittest.mock import Mock, patch

import httpx
from x402.schemas import PaymentPayload

from payments.checkout import CheckoutError
from payments.signing_runtime import SigningRuntimeError
from payments.tests import test_checkout_http as checkout_http
from seller.access import require_principal
from seller.app import app
from seller.authorization_api import get_authorization_service
from seller.orders import Principal
from seller.payment_execution import PaymentExecutionService
from seller.payment_execution_api import get_execution_service


class PaymentExecutionIntegrationTest(checkout_http.CheckoutHTTPTest):
    def setUp(self):
        super().setUp()
        self.signing_client = Mock()

    def execution_service(self):
        return PaymentExecutionService(
            self.checkout,
            self.gateway,
            signing_client=self.signing_client,
        )

    async def execute_request(self, principal=None, auth=True):
        execution = self.execution_service()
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
                    headers=(
                        {"Authorization": "Bearer test-token"}
                        if auth else {}
                    ),
                    json={
                        "authorization_id":
                            self.authorization["authorization_id"],
                    },
                )

    async def prepare_payload(self):
        quote = await self.request()
        self.assertEqual(quote.status_code, 402, quote.text)

        def sign(**kwargs):
            headers = self.paid_header(quote)
            self.checkout.mark_claimed(
                self.principal, self.order_id
            )
            return PaymentPayload.model_validate_json(
                base64.b64decode(headers["PAYMENT-SIGNATURE"])
            )

        return sign

    async def test_execution_submits_only_once(self):
        self.signing_client.sign.side_effect = (
            await self.prepare_payload()
        )
        first = await self.execute_request()
        repeated = await self.execute_request()

        self.assertEqual(first.status_code, 202, first.text)
        self.assertEqual(repeated.status_code, 202)
        self.assertEqual(first.json()["phase"], "submitted")
        self.assertEqual(self.gateway.settle_calls, 1)
        self.signing_client.sign.assert_called_once_with(
            access_token="test-token",
            order_id=self.order_id,
            authorization_id=self.authorization["authorization_id"],
            expected_payment_id=first.json()["payment"]["payment_id"],
        )

    async def test_concurrent_execution_does_not_duplicate_payment(self):
        self.signing_client.sign.side_effect = (
            await self.prepare_payload()
        )
        execution = self.execution_service()

        results = await asyncio.gather(
            *[
                execution.execute(
                    self.principal,
                    self.order_id,
                    self.authorization["authorization_id"],
                    access_token="test-token",
                )
                for _ in range(2)
            ],
            return_exceptions=True,
        )

        self.assertEqual(self.gateway.settle_calls, 1)
        checkout = self.checkout.get(
            self.principal, self.order_id
        )
        self.assertEqual(checkout["phase"], "submitted")
        self.assertTrue(any(
            getattr(result, "status_code", None) == 202
            for result in results
        ))

    async def test_lost_response_does_not_trigger_resubmission(self):
        self.signing_client.sign.side_effect = (
            await self.prepare_payload()
        )
        self.gateway.timeout = True

        first = await self.execute_request()
        repeated = await self.execute_request()

        self.assertEqual(first.status_code, 202, first.text)
        self.assertEqual(repeated.status_code, 202)
        self.assertEqual(repeated.json()["phase"], "submitting")
        self.assertEqual(self.gateway.settle_calls, 1)
        self.signing_client.sign.assert_called_once()

    async def test_lost_signing_response_does_not_sign_again(self):
        sign = await self.prepare_payload()

        def lost_response(**kwargs):
            sign(**kwargs)
            raise SigningRuntimeError(
                503, "signing_outcome_unknown_consult_existing_payment"
            )

        self.signing_client.sign.side_effect = lost_response
        first = await self.execute_request()
        repeated = await self.execute_request()

        self.assertEqual(first.status_code, 503)
        self.assertEqual(repeated.status_code, 202)
        self.assertEqual(repeated.json()["phase"], "claimed")
        self.assertEqual(self.gateway.settle_calls, 0)
        self.signing_client.sign.assert_called_once()

    async def test_missing_remote_runtime_blocks_execution(self):
        execution = PaymentExecutionService(
            self.checkout, self.gateway, signing_client=None
        )
        with self.assertRaises(CheckoutError) as error:
            await execution.execute(
                self.principal,
                self.order_id,
                self.authorization["authorization_id"],
                access_token="test-token",
            )

        self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(self.gateway.settle_calls, 0)

    async def test_missing_forwarded_token_blocks_execution(self):
        with self.assertRaises(CheckoutError) as error:
            await self.execution_service().execute(
                self.principal,
                self.order_id,
                self.authorization["authorization_id"],
            )

        self.assertEqual(error.exception.status_code, 401)
        self.signing_client.sign.assert_not_called()
        self.assertEqual(self.gateway.settle_calls, 0)

    async def test_execution_requires_authentication(self):
        response = await self.execute_request(auth=False)

        self.assertEqual(response.status_code, 401)
        self.signing_client.sign.assert_not_called()
        self.assertEqual(self.gateway.settle_calls, 0)

    async def test_foreign_company_cannot_execute_payment(self):
        response = await self.execute_request(
            principal=Principal("foreign-company", "foreign-user")
        )

        self.assertEqual(response.status_code, 404)
        self.signing_client.sign.assert_not_called()
        self.assertEqual(self.gateway.settle_calls, 0)

    async def test_foreign_user_cannot_approve_authorization(self):
        overrides = {
            get_authorization_service: lambda: self.service,
            require_principal: lambda: Principal(
                self.principal.company_id, "foreign-user"
            ),
        }
        identifier = self.authorization["authorization_id"]
        before = self.store.load(self.principal.company_id)

        with patch.dict(app.dependency_overrides, overrides):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                response = await client.post(
                    f"/authorizations/{identifier}/approve"
                )

        self.assertIn(response.status_code, {403, 404})
        self.assertEqual(
            self.store.load(self.principal.company_id), before
        )
        self.assertEqual(self.gateway.settle_calls, 0)
