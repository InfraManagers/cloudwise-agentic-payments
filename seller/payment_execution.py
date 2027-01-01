"""Execução x402 com assinatura delegada ao runtime privado."""

import base64

from starlette.concurrency import run_in_threadpool

from payments.checkout import CheckoutError
from seller.checkout_api import pending_response, process_checkout


class PaymentExecutionService:
    def __init__(self, checkout, gateway, signing_client=None):
        self.checkout = checkout
        self.gateway = gateway
        self.signing_client = signing_client

    async def execute(
        self,
        principal,
        order_id,
        authorization_id,
        *,
        access_token=None,
    ):
        if (
            not isinstance(access_token, str)
            or not access_token.strip()
            or len(access_token) > 16384
        ):
            raise CheckoutError(401, "access_token_required")

        existing = await run_in_threadpool(
            self.checkout.prepare,
            principal,
            order_id,
            authorization_id,
        )

        # Uma tentativa existente segue somente para recuperação.
        if existing["phase"] != "prepared":
            return pending_response(existing)

        quote = await process_checkout(
            principal,
            order_id,
            authorization_id,
            None,
            self.checkout,
            self.gateway,
        )
        if quote.status_code != 402:
            return quote

        if self.signing_client is None:
            raise CheckoutError(
                503, "Private signing runtime is not configured."
            )

        payload = await run_in_threadpool(
            self.signing_client.sign,
            access_token=access_token,
            order_id=order_id,
            authorization_id=authorization_id,
            expected_payment_id=existing["payment"]["payment_id"],
        )

        payment_header = base64.b64encode(
            payload.model_dump_json(by_alias=True).encode()
        ).decode()

        return await process_checkout(
            principal,
            order_id,
            authorization_id,
            payment_header,
            self.checkout,
            self.gateway,
        )
