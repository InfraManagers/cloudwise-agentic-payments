"""Execute authorized x402 payments without automatic resubmission."""

import base64

from starlette.concurrency import run_in_threadpool

from payments.checkout import CheckoutError
from payments.checkout_signing import create_checkout_payload
from seller.checkout_api import (
    pending_response,
    process_checkout,
)


class PaymentExecutionService:
    def __init__(self, checkout, gateway, key_factory):
        self.checkout = checkout
        self.gateway = gateway
        self.key_factory = key_factory

    async def execute(self, principal, order_id, authorization_id):
        existing = await run_in_threadpool(
            self.checkout.prepare,
            principal,
            order_id,
            authorization_id,
        )

        # Never sign again when an attempt already exists.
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

        if self.key_factory is None:
            raise CheckoutError(
                503, "Payment signing is not configured."
            )

        payload = await run_in_threadpool(
            create_checkout_payload,
            self.checkout,
            principal,
            order_id,
            authorization_id,
            self.key_factory,
        )

        payment_header = base64.b64encode(
            payload.model_dump_json(by_alias=True).encode()
        ).decode()

        # Exactly one submission. Uncertain outcomes require recovery.
        return await process_checkout(
            principal,
            order_id,
            authorization_id,
            payment_header,
            self.checkout,
            self.gateway,
        )
