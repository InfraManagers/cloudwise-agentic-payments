"""Tests for deterministic automatic purchase orchestration."""

from typing import Any
from unittest.mock import Mock

import pytest

from buyer.adapters.payment_client import (
    PaymentClient,
    PaymentUnavailableError,
)
from buyer.models.identity import Principal
from buyer.services.order_intent import OrderIntentService
from buyer.services.purchase import PurchaseService


@pytest.fixture
def context(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Principal, Mock, PurchaseService, dict[str, Any]]:
    principal = Principal(
        company_id="company-alpha",
        user_id="user-alpha",
    )

    payments = Mock(spec=PaymentClient)
    intents = Mock(spec=OrderIntentService)
    service = PurchaseService(intents, payments)

    prepared: dict[str, Any] = {
        "task_id": "task-alpha",
        "requires_recovery": False,
        "order": {
            "order_id": "order-alpha",
            "payment_id": None,
        },
        "authorization": {
            "authorization_id": "authorization-alpha",
            "order_id": "order-alpha",
            "company_id": principal.company_id,
            "user_id": principal.user_id,
            "status": "approved",
            "human_approval_required": False,
            "approved_by": None,
        },
    }

    monkeypatch.setattr(service, "prepare", Mock(return_value=prepared))
    payments.execute.return_value = {"phase": "submitted"}

    return principal, payments, service, prepared


def test_automatic_purchase_when_authorized(
    context: tuple[Principal, Mock, PurchaseService, dict[str, Any]],
) -> None:
    principal, payments, service, _ = context

    result = service.run(principal, "task-alpha")

    assert result["execution_status"] == "execution_requested"
    assert result["execution"]["phase"] == "submitted"

    payments.execute.assert_called_once_with("order-alpha", "authorization-alpha")


def test_purchase_waits_for_human_approval(
    context: tuple[Principal, Mock, PurchaseService, dict[str, Any]],
) -> None:
    principal, payments, service, prepared = context

    prepared["authorization"]["status"] = "awaiting_approval"
    prepared["authorization"]["human_approval_required"] = True

    result = service.run(principal, "task-alpha")

    assert result["execution_status"] == "awaiting_human_approval"
    payments.execute.assert_not_called()


@pytest.mark.parametrize("status", ["rejected", "expired", "revoked"])
def test_invalid_authorization_blocks_purchase(
    context: tuple[Principal, Mock, PurchaseService, dict[str, Any]], status: str
) -> None:
    principal, payments, service, prepared = context

    prepared["authorization"]["status"] = status

    result = service.run(principal, "task-alpha")

    assert result["execution_status"] == "blocked"
    payments.execute.assert_not_called()


@pytest.mark.parametrize("approved_by", [None, "another-user"])
def test_human_approval_must_match_owner(
    context: tuple[Principal, Mock, PurchaseService, dict[str, Any]], approved_by: str | None
) -> None:
    principal, payments, service, prepared = context

    prepared["authorization"]["human_approval_required"] = True
    prepared["authorization"]["approved_by"] = approved_by

    result = service.run(principal, "task-alpha")

    assert result["execution_status"] == "awaiting_human_approval"
    payments.execute.assert_not_called()


def test_purchase_after_valid_human_approval(
    context: tuple[Principal, Mock, PurchaseService, dict[str, Any]],
) -> None:
    principal, payments, service, prepared = context

    prepared["authorization"]["human_approval_required"] = True
    prepared["authorization"]["approved_by"] = principal.user_id

    result = service.run(principal, "task-alpha")

    assert result["execution_status"] == "execution_requested"
    payments.execute.assert_called_once()


def test_existing_payment_requires_recovery(
    context: tuple[Principal, Mock, PurchaseService, dict[str, Any]],
) -> None:
    principal, payments, service, prepared = context

    prepared["order"]["payment_id"] = "existing-payment"

    result = service.run(principal, "task-alpha")

    assert result["execution_status"] == "recovery_required"
    payments.execute.assert_not_called()


def test_pending_order_does_not_execute_again(
    context: tuple[Principal, Mock, PurchaseService, dict[str, Any]],
) -> None:
    principal, payments, service, prepared = context

    prepared["requires_recovery"] = True
    prepared.pop("authorization")

    result = service.run(principal, "task-alpha")

    assert result["execution_status"] == "recovery_required"
    payments.execute.assert_not_called()


@pytest.mark.parametrize(
    "field",
    ["company_id", "user_id", "order_id"],
)
def test_invalid_authorization_binding(
    context: tuple[Principal, Mock, PurchaseService, dict[str, Any]], field: str
) -> None:
    principal, payments, service, prepared = context

    prepared["authorization"][field] = "invalid-binding"

    with pytest.raises(PaymentUnavailableError):
        service.run(principal, "task-alpha")

    payments.execute.assert_not_called()


def test_uncertain_execution_is_not_retried(
    context: tuple[Principal, Mock, PurchaseService, dict[str, Any]],
) -> None:
    principal, payments, service, _ = context

    payments.execute.side_effect = PaymentUnavailableError("Simulated response loss.")

    with pytest.raises(PaymentUnavailableError):
        service.run(principal, "task-alpha")

    payments.execute.assert_called_once()
