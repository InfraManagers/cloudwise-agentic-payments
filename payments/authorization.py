"""Autorizações vinculadas ao pedido e à política financeira."""

import json
from copy import deepcopy
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from payments.policy import (
    BudgetSnapshot,
    FinancialPolicy,
    PURCHASE_ACTION,
    evaluate_policy,
    order_validator,
    require_datetime,
)


class AuthorizationError(Exception):
    def __init__(self, status_code, reason):
        super().__init__(reason)
        self.status_code = status_code
        self.reason = reason


def fingerprint(value):
    def encode(item):
        if isinstance(item, datetime):
            return item.isoformat()
        if isinstance(item, (set, frozenset)):
            return sorted(item)
        raise TypeError("Tipo não suportado no vínculo da autorização.")

    serialized = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        default=encode,
    )
    return sha256(serialized.encode("utf-8")).hexdigest()


def order_binding(order):
    fields = (
        "order_id", "company_id", "user_id", "task_id", "resource_id",
        "assessment", "offer_snapshot", "expires_at",
    )
    return fingerprint({field: order[field] for field in fields})


class AuthorizationService:
    def __init__(
        self, store, load_policy, load_order, can_access_task, clock=None
    ):
        self.store = store
        self.load_policy = load_policy
        self.load_order = load_order
        self.can_access_task = can_access_task
        self.clock = clock or (lambda: datetime.now(UTC))

    def _run(self, principal, operation, initialize=False):
        for _ in range(8):
            policy = self.load_policy(principal.company_id)
            if not isinstance(policy, FinancialPolicy):
                raise AuthorizationError(503, "policy_missing")

            if (
                policy.company_id != principal.company_id
                or policy.owner_user_id != principal.user_id
            ):
                raise AuthorizationError(403, "owner_required")

            current = self.clock()
            require_datetime(current)
            revision, state = self.store.load(principal.company_id)

            if state is None:
                if not initialize:
                    raise AuthorizationError(409, "budget_not_configured")
                state = {
                    "owner_user_id": principal.user_id,
                    "budget_id": policy.budget_id,
                    "policy_version": None,
                    "policy_binding": None,
                    "total_budget_units": 0,
                    "confirmed_units": 0,
                    "reserved_units": 0,
                    "authorizations": {},
                    "order_index": {},
                }

            if state["owner_user_id"] != principal.user_id:
                raise AuthorizationError(403, "owner_required")

            result, changed = operation(policy, state, current)
            if not changed:
                return deepcopy(result)

            if self.store.save(principal.company_id, revision, state):
                return deepcopy(result)

        raise AuthorizationError(409, "concurrent_update_retry")

    @staticmethod
    def _budget_view(state):
        return {
            field: state[field]
            for field in (
                "budget_id", "total_budget_units",
                "confirmed_units", "reserved_units",
            )
        }

    def configure(self, principal):
        """Instala uma política obtida da fonte confiável do backend."""

        def operation(policy, state, current):
            binding = fingerprint(asdict(policy))

            if state["budget_id"] != policy.budget_id:
                raise AuthorizationError(409, "budget_id_cannot_change")

            if state["policy_binding"] == binding:
                return self._budget_view(state), False

            if not policy.valid_from <= current < policy.expires_at:
                raise AuthorizationError(403, "policy_not_valid")

            if state["policy_version"] == policy.version:
                raise AuthorizationError(409, "new_policy_version_required")

            committed = state["confirmed_units"] + state["reserved_units"]
            if policy.total_budget_units < committed:
                raise AuthorizationError(409, "budget_below_committed_amount")

            state["policy_version"] = policy.version
            state["policy_binding"] = binding
            state["total_budget_units"] = policy.total_budget_units
            return self._budget_view(state), True

        return self._run(principal, operation, initialize=True)

    def _order(self, principal, order_id):
        order = self.load_order(principal, order_id)
        if order is None:
            raise AuthorizationError(404, "order_not_found")
        if (
            not order_validator().is_valid(order)
            or order["order_id"] != order_id
        ):
            raise AuthorizationError(422, "invalid_order")
        return order

    @staticmethod
    def _active_policy(policy, state):
        if state["policy_binding"] != fingerprint(asdict(policy)):
            raise AuthorizationError(409, "policy_not_configured")
        if state["budget_id"] != policy.budget_id:
            raise AuthorizationError(409, "budget_not_allowed")

    def _evaluate(self, principal, policy, state, order, current, entry=None):
        self._active_policy(policy, state)

        own_reservation = 0
        if entry is not None and entry["reservation_state"] == "reserved":
            own_reservation = entry["amount_units"]

        budget = BudgetSnapshot(
            company_id=principal.company_id,
            budget_id=state["budget_id"],
            confirmed_units=state["confirmed_units"],
            reserved_units=state["reserved_units"] - own_reservation,
        )
        decision = evaluate_policy(
            order,
            principal,
            policy,
            budget,
            can_access_task=self.can_access_task,
            at=current,
        )
        if decision.status == "blocked":
            raise AuthorizationError(403, decision.reason)
        return decision

    @staticmethod
    def _entry(state, authorization_id):
        entry = state["authorizations"].get(authorization_id)
        if entry is None:
            raise AuthorizationError(404, "authorization_not_found")
        return entry

    @staticmethod
    def _check_binding(entry, policy, order, current):
        authorization = entry["authorization"]

        if entry["policy_binding"] != fingerprint(asdict(policy)):
            raise AuthorizationError(409, "policy_changed")
        if entry["order_binding"] != order_binding(order):
            raise AuthorizationError(409, "order_changed")
        if authorization["status"] not in {"approved", "awaiting_approval"}:
            raise AuthorizationError(403, "authorization_not_active")

        expires_at = datetime.fromisoformat(
            authorization["expires_at"].replace("Z", "+00:00")
        )
        if current >= expires_at:
            raise AuthorizationError(403, "authorization_expired")

    def issue(self, principal, order_id):
        def operation(policy, state, current):
            order = self._order(principal, order_id)
            existing_id = state["order_index"].get(order_id)
            entry = (
                state["authorizations"][existing_id]
                if existing_id is not None else None
            )

            if entry is not None:
                self._check_binding(entry, policy, order, current)

            decision = self._evaluate(
                principal, policy, state, order, current, entry
            )
            if entry is not None:
                return entry["authorization"], False

            automatic = decision.status == "eligible"
            authorization_id = str(uuid4())
            expires_at = min(
                current + timedelta(minutes=15),
                policy.expires_at,
                datetime.fromisoformat(
                    order["expires_at"].replace("Z", "+00:00")
                ),
            )

            authorization = {
                "authorization_id": authorization_id,
                "company_id": principal.company_id,
                "user_id": principal.user_id,
                "order_id": order_id,
                "offer_id": order["offer_snapshot"]["offer_id"],
                "offer_version": order["offer_snapshot"]["version"],
                "action": PURCHASE_ACTION,
                "payment_terms": deepcopy(
                    order["offer_snapshot"]["payment_terms"]
                ),
                "policy_version": policy.version,
                "status": "approved" if automatic else "awaiting_approval",
                "human_approval_required": not automatic,
                "approved_by": None,
                "approved_at": current.isoformat() if automatic else None,
                "created_at": current.isoformat(),
                "expires_at": expires_at.isoformat(),
            }

            state["authorizations"][authorization_id] = {
                "authorization": authorization,
                "order_binding": order_binding(order),
                "policy_binding": fingerprint(asdict(policy)),
                "amount_units": decision.amount_units,
                "reservation_state": "reserved" if automatic else "none",
            }
            state["order_index"][order_id] = authorization_id

            if automatic:
                state["reserved_units"] += decision.amount_units

            return authorization, True

        return self._run(principal, operation)

    def approve(self, principal, authorization_id):
        def operation(policy, state, current):
            entry = self._entry(state, authorization_id)
            authorization = entry["authorization"]
            order = self._order(principal, authorization["order_id"])

            self._check_binding(entry, policy, order, current)
            self._evaluate(
                principal, policy, state, order, current, entry
            )

            if authorization["status"] == "approved":
                return authorization, False

            if entry["reservation_state"] != "none":
                raise AuthorizationError(409, "invalid_reservation_state")

            state["reserved_units"] += entry["amount_units"]
            entry["reservation_state"] = "reserved"
            authorization["status"] = "approved"
            authorization["approved_by"] = principal.user_id
            authorization["approved_at"] = current.isoformat()
            return authorization, True

        return self._run(principal, operation)

    def validate(self, principal, authorization_id):
        """Revalida a autorização; não a consome nem solicita assinatura."""

        def operation(policy, state, current):
            entry = self._entry(state, authorization_id)
            authorization = entry["authorization"]
            order = self._order(principal, authorization["order_id"])

            self._check_binding(entry, policy, order, current)
            self._evaluate(
                principal, policy, state, order, current, entry
            )

            if (
                authorization["status"] != "approved"
                or entry["reservation_state"] != "reserved"
            ):
                raise AuthorizationError(403, "approval_required")

            if (
                authorization["human_approval_required"]
                and authorization["approved_by"] != policy.owner_user_id
            ):
                raise AuthorizationError(403, "human_approval_missing")

            return authorization, False

        return self._run(principal, operation)

    def revoke(self, principal, authorization_id):
        def operation(policy, state, current):
            entry = self._entry(state, authorization_id)
            authorization = entry["authorization"]

            if entry["reservation_state"] in {"claimed", "settled"}:
                raise AuthorizationError(409, "payment_requires_reconciliation")

            if authorization["status"] == "revoked":
                return authorization, False

            if entry["reservation_state"] == "reserved":
                if state["reserved_units"] < entry["amount_units"]:
                    raise AuthorizationError(409, "invalid_budget_state")
                state["reserved_units"] -= entry["amount_units"]

            entry["reservation_state"] = "released"
            authorization["status"] = "revoked"

            order_id = authorization["order_id"]
            if state["order_index"].get(order_id) == authorization_id:
                del state["order_index"][order_id]

            return authorization, True

        return self._run(principal, operation)

    def budget(self, principal):
        return self._run(
            principal,
            lambda policy, state, current: (
                self._budget_view(state), False
            ),
        )
