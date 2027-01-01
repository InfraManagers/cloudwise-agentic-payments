"""Tests for the authenticated financial HTTP adapter."""

import json
from typing import Any

import httpx
import pytest

from buyer.adapters.payment_client import (
    PaymentClient,
    PaymentRejectedError,
    PaymentUnavailableError,
)


@pytest.mark.parametrize(
    "operation,args,method,path,body",
    [
        ("configure_budget", (), "POST", "/financial/budget/configure", None),
        ("get_budget", (), "GET", "/financial/budget", None),
        (
            "create_order",
            ({"task_id": "task-alpha"}, "stable-key"),
            "POST",
            "/orders",
            {"task_id": "task-alpha"},
        ),
        (
            "authorize",
            ("11111111-1111-4111-8111-111111111111",),
            "POST",
            "/orders/11111111-1111-4111-8111-111111111111/authorization",
            None,
        ),
        (
            "execute",
            ("11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"),
            "POST",
            "/orders/11111111-1111-4111-8111-111111111111/execute",
            {"authorization_id": "22222222-2222-4222-8222-222222222222"},
        ),
        (
            "get_payment",
            ("11111111-1111-4111-8111-111111111111",),
            "GET",
            "/orders/11111111-1111-4111-8111-111111111111/payment",
            None,
        ),
        (
            "confirm",
            ("11111111-1111-4111-8111-111111111111",),
            "POST",
            "/orders/11111111-1111-4111-8111-111111111111/confirm",
            None,
        ),
        (
            "get_result",
            ("11111111-1111-4111-8111-111111111111",),
            "GET",
            "/orders/11111111-1111-4111-8111-111111111111/result",
            None,
        ),
        (
            "get_order",
            ("11111111-1111-4111-8111-111111111111",),
            "GET",
            "/orders/11111111-1111-4111-8111-111111111111",
            None,
        ),
        (
            "approve",
            ("22222222-2222-4222-8222-222222222222",),
            "POST",
            "/authorizations/22222222-2222-4222-8222-222222222222/approve",
            None,
        ),
    ],
)
def test_financial_operations(
    operation: str,
    args: tuple[Any, ...],
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert request.method == method
        assert request.url.path == path
        assert request.headers["Authorization"] == "Bearer test-token"

        if operation == "create_order":
            assert request.headers["Idempotency-Key"] == "stable-key"
        else:
            assert "Idempotency-Key" not in request.headers

        if body is not None:
            assert json.loads(request.content) == body

        return httpx.Response(200, json={"ok": True})

    client = PaymentClient(
        "https://seller.invalid/",
        "test-token",
        transport=httpx.MockTransport(handler),
    )

    assert getattr(client, operation)(*args) == {"ok": True}
    assert len(calls) == 1


@pytest.mark.parametrize("status", [200, 201, 202])
def test_success_statuses(status: int) -> None:
    client = PaymentClient(
        "https://seller.invalid",
        "test-token",
        transport=httpx.MockTransport(lambda request: httpx.Response(status, json={"ok": True})),
    )

    assert client.get_budget() == {"ok": True}


@pytest.mark.parametrize("status", [302, 400, 401, 403, 404, 409, 422, 429])
def test_rejected_operations(status: int) -> None:
    client = PaymentClient(
        "https://seller.invalid",
        "test-token",
        transport=httpx.MockTransport(lambda request: httpx.Response(status)),
    )

    with pytest.raises(PaymentRejectedError) as error:
        client.get_budget()

    assert error.value.status_code == status


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_server_errors_are_not_retried(status: int) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status)

    client = PaymentClient(
        "https://seller.invalid",
        "test-token",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(PaymentUnavailableError):
        client.execute(
            "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
        )

    assert calls == 1


def test_timeout_does_not_trigger_another_payment() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("Simulated response loss.", request=request)

    client = PaymentClient(
        "https://seller.invalid",
        "test-token",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(PaymentUnavailableError):
        client.execute(
            "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
        )

    assert calls == 1


@pytest.mark.parametrize("body", ["invalid-json", "[]", "null", "42"])
def test_invalid_financial_response(body: str) -> None:
    client = PaymentClient(
        "https://seller.invalid",
        "test-token",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text=body)),
    )

    with pytest.raises(PaymentUnavailableError):
        client.get_budget()


@pytest.mark.parametrize(
    "invalid_id",
    [
        "../financial/budget",
        "../../authorizations",
        "https://external.invalid",
        "//external.invalid",
        "%2e%2e%2f",
        "invalid?query=value",
        "invalid#fragment",
        "",
    ],
)
@pytest.mark.parametrize(
    "operation",
    [
        "authorize",
        "execute",
        "get_payment",
        "confirm",
        "get_result",
        "get_order",
        "approve",
    ],
)
def test_invalid_identifier_blocks_http_request(
    invalid_id: str,
    operation: str,
) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"ok": True})

    client = PaymentClient(
        "https://seller.invalid",
        "test-token",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(PaymentRejectedError) as error:
        if operation == "execute":
            client.execute(
                invalid_id,
                "22222222-2222-4222-8222-222222222222",
            )
        else:
            getattr(client, operation)(invalid_id)

    assert error.value.status_code == 422
    assert not calls


def test_invalid_execution_authorization_blocks_request() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"ok": True})

    client = PaymentClient(
        "https://seller.invalid",
        "test-token",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(PaymentRejectedError) as error:
        client.execute(
            "11111111-1111-4111-8111-111111111111",
            "../invalid-authorization",
        )

    assert error.value.status_code == 422
    assert not calls
