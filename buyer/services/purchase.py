"""Deterministic orchestration of authorized infrastructure purchases."""

from typing import Any

from buyer.adapters.payment_client import (
    PaymentClient,
    PaymentUnavailableError,
)
from buyer.models.contracts import validate_contract
from buyer.models.identity import Principal
from buyer.services.order_intent import OrderIntentService


class PurchaseService:
    def __init__(
        self,
        intents: OrderIntentService,
        payments: PaymentClient,
    ) -> None:
        self.intents = intents
        self.payments = payments

    def prepare(
        self,
        principal: Principal,
        task_id: str,
    ) -> dict[str, Any]:
        payload, key = self.intents.build(principal, task_id)

        budget = self.payments.configure_budget()

        order = self.payments.create_order(payload, key)
        validate_contract("Order", order)

        if (
            order["task_id"] != task_id
            or order["company_id"] != principal.company_id
            or order["user_id"] != principal.user_id
            or order["offer_snapshot"]["offer_id"] != payload["offer_id"]
            or order["offer_snapshot"]["version"] != payload["offer_version"]
            or order["resource_id"] != payload["resource_id"]
            or order["assessment"] != payload["assessment"]
        ):
            raise PaymentUnavailableError("Order binding mismatch.")

        if order["status"] not in {
            "awaiting_authorization",
            "awaiting_payment",
        }:
            return {
                "task_id": task_id,
                "order": order,
                "budget": budget,
                "requires_recovery": True,
            }

        authorization = self.payments.authorize(order["order_id"])
        validate_contract("Authorization", authorization)

        if (
            authorization["order_id"] != order["order_id"]
            or authorization["company_id"] != principal.company_id
            or authorization["payment_terms"] != order["offer_snapshot"]["payment_terms"]
        ):
            raise PaymentUnavailableError("Authorization binding mismatch.")

        return {
            "task_id": task_id,
            "order": order,
            "authorization": authorization,
            "budget": self.payments.get_budget(),
            "requires_recovery": False,
        }

    def run(
        self,
        principal: Principal,
        task_id: str,
    ) -> dict[str, Any]:
        prepared = self.prepare(principal, task_id)

        if prepared["requires_recovery"]:
            return {
                **prepared,
                "execution_status": "recovery_required",
            }

        order = prepared["order"]
        authorization = prepared["authorization"]

        if (
            authorization["user_id"] != principal.user_id
            or authorization["company_id"] != principal.company_id
            or authorization["order_id"] != order["order_id"]
        ):
            raise PaymentUnavailableError("Authorization binding mismatch.")

        if authorization["status"] == "awaiting_approval":
            return {
                **prepared,
                "execution_status": "awaiting_human_approval",
            }

        if authorization["status"] != "approved":
            return {
                **prepared,
                "execution_status": "blocked",
            }

        if (
            authorization["human_approval_required"]
            and authorization["approved_by"] != principal.user_id
        ):
            return {
                **prepared,
                "execution_status": "awaiting_human_approval",
            }

        if order["payment_id"] is not None:
            return {
                **prepared,
                "execution_status": "recovery_required",
            }

        execution = self.payments.execute(
            order["order_id"],
            authorization["authorization_id"],
        )

        return {
            **prepared,
            "execution_status": "execution_requested",
            "execution": execution,
        }
