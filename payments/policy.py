"""Avaliação determinística de elegibilidade financeira.

Este módulo não concede assinatura, não reserva orçamento e não paga.
A autorização persistente e a reserva serão implementadas separadamente.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from seller.orders import Principal

NETWORK = "eip155:84532"
ASSET = "0x036CbD53842c5426634e7929541eC2318f3dCF7e"
PURCHASE_ACTION = "purchase_optimization_plan"
ROOT = Path(__file__).resolve().parent.parent


def require_units(value: int) -> None:
    if type(value) is not int or value < 0:
        raise ValueError("Valores financeiros devem ser inteiros não negativos.")


def require_datetime(value: datetime) -> None:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Data deve incluir fuso horário.")


@dataclass(frozen=True)
class FinancialPolicy:
    company_id: str
    owner_user_id: str
    version: str
    budget_id: str
    max_purchase_units: int
    automatic_limit_units: int
    total_budget_units: int
    allowed_offer_ids: frozenset[str]
    allowed_actions: frozenset[str]
    allowed_recipients: frozenset[str]
    valid_from: datetime
    expires_at: datetime
    network: str = NETWORK
    asset: str = ASSET

    def __post_init__(self):
        for value in (
            self.company_id,
            self.owner_user_id,
            self.version,
            self.budget_id,
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Identificadores da política são obrigatórios.")

        for value in (
            self.max_purchase_units,
            self.automatic_limit_units,
            self.total_budget_units,
        ):
            require_units(value)

        if self.automatic_limit_units > self.max_purchase_units:
            raise ValueError("Limite automático excede o limite por compra.")

        for values in (
            self.allowed_offer_ids,
            self.allowed_actions,
            self.allowed_recipients,
        ):
            if not isinstance(values, frozenset):
                raise ValueError("Permissões devem usar conjuntos imutáveis.")
            if any(not isinstance(item, str) or not item.strip() for item in values):
                raise ValueError("Permissão inválida.")

        for address in self.allowed_recipients:
            if (
                not re.fullmatch(r"0x[0-9a-fA-F]{40}", address)
                or address.lower() == "0x" + "0" * 40
            ):
                raise ValueError("Destinatário inválido na política.")

        require_datetime(self.valid_from)
        require_datetime(self.expires_at)
        if self.expires_at <= self.valid_from:
            raise ValueError("Validade da política inválida.")


@dataclass(frozen=True)
class BudgetSnapshot:
    company_id: str
    budget_id: str
    confirmed_units: int
    reserved_units: int

    def __post_init__(self):
        if not self.company_id.strip() or not self.budget_id.strip():
            raise ValueError("Identificação do orçamento obrigatória.")
        require_units(self.confirmed_units)
        require_units(self.reserved_units)


@dataclass(frozen=True)
class PolicyDecision:
    status: Literal["blocked", "approval_required", "eligible"]
    reason: str
    amount_units: int | None = None


@lru_cache(maxsize=1)
def order_validator():
    contracts = ROOT / "contracts"
    offer = json.loads(
        (contracts / "offer.schema.json").read_text(encoding="utf-8")
    )
    transaction = json.loads(
        (contracts / "transaction.schema.json").read_text(encoding="utf-8")
    )
    checker = FormatChecker()
    if checker.conforms("ontem", "date-time"):
        raise RuntimeError("Validação de datas indisponível.")

    registry = Registry().with_resources([
        (
            "https://cloudwise.invalid/contracts/offer.schema.json",
            Resource.from_contents(offer),
        ),
        (transaction["$id"], Resource.from_contents(transaction)),
    ])
    return Draft202012Validator(
        {"$ref": transaction["$id"] + "#/$defs/Order"},
        registry=registry,
        format_checker=checker,
    )


def evaluate_policy(
    order: dict[str, Any],
    principal: Principal,
    policy: FinancialPolicy | None,
    budget: BudgetSnapshot | None,
    *,
    can_access_task: Callable[[Principal, str], bool],
    action: str = PURCHASE_ACTION,
    at: datetime | None = None,
) -> PolicyDecision:
    current = at if at is not None else datetime.now(UTC)
    require_datetime(current)

    def blocked(reason):
        return PolicyDecision("blocked", reason)

    if policy is None:
        return blocked("policy_missing")
    if budget is None:
        return blocked("budget_missing")
    if not order_validator().is_valid(order):
        return blocked("invalid_order")

    if (
        principal.company_id != policy.company_id
        or principal.user_id != policy.owner_user_id
        or order["company_id"] != principal.company_id
        or order["user_id"] != principal.user_id
    ):
        return blocked("identity_not_allowed")

    try:
        task_allowed = can_access_task(principal, order["task_id"])
    except Exception:
        return blocked("task_access_unavailable")
    if task_allowed is not True:
        return blocked("task_not_allowed")

    if (
        budget.company_id != policy.company_id
        or budget.budget_id != policy.budget_id
    ):
        return blocked("budget_not_allowed")

    if not policy.valid_from <= current < policy.expires_at:
        return blocked("policy_not_valid")

    expires_at = datetime.fromisoformat(
        order["expires_at"].replace("Z", "+00:00")
    )
    if current >= expires_at:
        return blocked("order_expired")

    if order["status"] not in {
        "awaiting_authorization", "awaiting_payment"
    }:
        return blocked("order_state_not_allowed")

    offer = order["offer_snapshot"]
    terms = offer["payment_terms"]

    if action not in policy.allowed_actions:
        return blocked("action_not_allowed")
    if offer["offer_id"] not in policy.allowed_offer_ids:
        return blocked("offer_not_allowed")
    if not offer["available"]:
        return blocked("offer_unavailable")

    if policy.network != NETWORK or terms["network"] != policy.network:
        return blocked("network_not_allowed")
    if (
        policy.asset.lower() != ASSET.lower()
        or terms["asset"].lower() != policy.asset.lower()
    ):
        return blocked("asset_not_allowed")

    recipients = {
        address.lower() for address in policy.allowed_recipients
    }
    if terms["recipient"].lower() not in recipients:
        return blocked("recipient_not_allowed")

    amount = int(terms["amount_units"])
    if amount > 2**256 - 1:
        return blocked("invalid_amount")
    if amount > policy.max_purchase_units:
        return blocked("purchase_limit_exceeded")

    available = (
        policy.total_budget_units
        - budget.confirmed_units
        - budget.reserved_units
    )
    if amount > available:
        return blocked("insufficient_budget")

    if amount > policy.automatic_limit_units:
        return PolicyDecision(
            "approval_required", "automatic_limit_exceeded", amount
        )

    return PolicyDecision("eligible", "within_policy", amount)
