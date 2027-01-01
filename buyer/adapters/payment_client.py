"""Authenticated HTTP client for Seller financial operations."""

from typing import Any
from uuid import UUID

import httpx


class PaymentUnavailableError(RuntimeError):
    """Financial operation outcome is unavailable."""


class PaymentRejectedError(RuntimeError):
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__("Financial operation rejected.")


def _validated_id(value: str) -> str:
    """Return a canonical UUID safe for use in financial request paths."""
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise PaymentRejectedError(422) from exc


class PaymentClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        timeout: float = 90.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.transport = transport

    def _request(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.token}",
        }

        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key

        try:
            with httpx.Client(
                base_url=self.base_url,
                timeout=self.timeout,
                transport=self.transport,
                follow_redirects=False,
            ) as client:
                response = client.request(
                    method,
                    path,
                    headers=headers,
                    json=payload,
                )

            if response.status_code >= 500:
                raise PaymentUnavailableError("Consult the existing order before retrying.")

            if response.status_code not in {200, 201, 202}:
                raise PaymentRejectedError(response.status_code)

            result = response.json()

        except (httpx.HTTPError, ValueError) as exc:
            raise PaymentUnavailableError("Consult the existing order before retrying.") from exc

        if not isinstance(result, dict):
            raise PaymentUnavailableError("Invalid financial response.")

        return result

    def configure_budget(self) -> dict[str, Any]:
        return self._request("POST", "/financial/budget/configure")

    def get_budget(self) -> dict[str, Any]:
        return self._request("GET", "/financial/budget")

    def create_order(
        self,
        payload: dict[str, Any],
        idempotency_key: str,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/orders",
            payload=payload,
            idempotency_key=idempotency_key,
        )

    def authorize(self, order_id: str) -> dict[str, Any]:
        return self._request("POST", f"/orders/{_validated_id(order_id)}/authorization")

    def execute(
        self,
        order_id: str,
        authorization_id: str,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/orders/{_validated_id(order_id)}/execute",
            payload={"authorization_id": _validated_id(authorization_id)},
        )

    def get_payment(self, order_id: str) -> dict[str, Any]:
        return self._request("GET", f"/orders/{_validated_id(order_id)}/payment")

    def confirm(self, order_id: str) -> dict[str, Any]:
        return self._request("POST", f"/orders/{_validated_id(order_id)}/confirm")

    def get_result(self, order_id: str) -> dict[str, Any]:
        return self._request("GET", f"/orders/{_validated_id(order_id)}/result")

    def get_order(self, order_id: str) -> dict[str, Any]:
        return self._request("GET", f"/orders/{_validated_id(order_id)}")

    def approve(self, authorization_id: str) -> dict[str, Any]:
        return self._request("POST", f"/authorizations/{_validated_id(authorization_id)}/approve")
