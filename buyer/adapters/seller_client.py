"""Read-only HTTP adapter for the CloudWise Seller."""

from typing import Any

import httpx

from buyer.models.contracts import ContractValidationError, validate_contract


class SellerUnavailableError(RuntimeError):
    """The Seller catalog could not be retrieved safely."""


class SellerClient:
    def __init__(
        self,
        base_url: str,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    def list_offers(self) -> list[dict[str, Any]]:
        try:
            with httpx.Client(
                base_url=self.base_url,
                timeout=self.timeout,
                transport=self.transport,
                follow_redirects=False,
            ) as client:
                response = client.get("/offers")
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise SellerUnavailableError("Seller catalog is unavailable.") from exc

        if not isinstance(payload, list):
            raise SellerUnavailableError("Seller returned an invalid catalog.")

        offers: list[dict[str, Any]] = []

        for offer in payload:
            if not isinstance(offer, dict):
                raise SellerUnavailableError("Seller returned an invalid offer.")

            try:
                validate_contract("Offer", offer)
            except ContractValidationError as exc:
                raise SellerUnavailableError("Seller offer failed contract validation.") from exc

            offers.append(offer)

        return offers
