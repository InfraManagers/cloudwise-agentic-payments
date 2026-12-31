import json
import unittest
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from payments.policy import (
    BudgetSnapshot,
    FinancialPolicy,
    evaluate_policy,
)
from payments.signature import SELLER
from seller.orders import Principal

ROOT = Path(__file__).resolve().parents[2]


class PolicyEngineTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(UTC)
        self.principal = Principal("company-alpha", "user-owner")

        assessment = json.loads(
            (ROOT / "contracts/examples/order-request.json").read_text(
                encoding="utf-8"
            )
        )["assessment"]

        offer = json.loads(
            (ROOT / "contracts/examples/offer.json").read_text(
                encoding="utf-8"
            )
        )
        offer["available"] = True
        offer["payment_terms"]["recipient"] = SELLER

        self.order = {
            "order_id": "order-policy-test",
            "company_id": "company-alpha",
            "user_id": "user-owner",
            "task_id": "task-alpha-001",
            "resource_id": "web-01",
            "assessment": assessment,
            "offer_snapshot": offer,
            "status": "awaiting_authorization",
            "created_at": self.now.isoformat(),
            "expires_at": (self.now + timedelta(minutes=30)).isoformat(),
            "payment_id": None,
            "delivery_id": None,
        }

        self.policy = FinancialPolicy(
            company_id="company-alpha",
            owner_user_id="user-owner",
            version="v1",
            budget_id="budget-demo-v1",
            max_purchase_units=5_000_000,
            automatic_limit_units=1_000_000,
            total_budget_units=10_000_000,
            allowed_offer_ids=frozenset({"ec2-16"}),
            allowed_actions=frozenset({"purchase_optimization_plan"}),
            allowed_recipients=frozenset({SELLER}),
            valid_from=self.now - timedelta(hours=1),
            expires_at=self.now + timedelta(hours=1),
        )
        self.budget = BudgetSnapshot(
            "company-alpha", "budget-demo-v1", 0, 0
        )

    def evaluate(self, **changes):
        arguments = {
            "order": self.order,
            "principal": self.principal,
            "policy": self.policy,
            "budget": self.budget,
            "can_access_task": lambda identity, task: (
                identity == self.principal and task == "task-alpha-001"
            ),
            "at": self.now,
        }
        arguments.update(changes)
        return evaluate_policy(**arguments)

    def test_purchase_within_policy_is_eligible(self):
        result = self.evaluate()
        self.assertEqual(result.status, "eligible")
        self.assertEqual(result.amount_units, 1_000_000)

    def test_above_automatic_limit_requires_approval(self):
        policy = replace(self.policy, automatic_limit_units=500_000)
        self.assertEqual(
            self.evaluate(policy=policy).status, "approval_required"
        )

    def test_absolute_limit_blocks_purchase(self):
        policy = replace(
            self.policy,
            max_purchase_units=500_000,
            automatic_limit_units=500_000,
        )
        self.assertEqual(
            self.evaluate(policy=policy).reason, "purchase_limit_exceeded"
        )

    def test_pending_reservations_reduce_available_budget(self):
        budget = replace(
            self.budget,
            confirmed_units=8_000_000,
            reserved_units=1_500_000,
        )
        self.assertEqual(
            self.evaluate(budget=budget).reason, "insufficient_budget"
        )

    def test_another_user_is_blocked(self):
        principal = Principal("company-alpha", "another-user")
        self.assertEqual(
            self.evaluate(principal=principal).reason,
            "identity_not_allowed",
        )

    def test_unowned_task_is_blocked(self):
        self.assertEqual(
            self.evaluate(can_access_task=lambda identity, task: False).reason,
            "task_not_allowed",
        )

    def test_expired_policy_is_blocked(self):
        policy = replace(
            self.policy,
            expires_at=self.now - timedelta(seconds=1),
        )
        self.assertEqual(
            self.evaluate(policy=policy).reason, "policy_not_valid"
        )

    def test_expired_order_is_blocked(self):
        order = deepcopy(self.order)
        order["expires_at"] = (
            self.now - timedelta(seconds=1)
        ).isoformat()
        self.assertEqual(
            self.evaluate(order=order).reason, "order_expired"
        )

    def test_unapproved_recipient_is_blocked(self):
        order = deepcopy(self.order)
        order["offer_snapshot"]["payment_terms"]["recipient"] = (
            "0x" + "2" * 40
        )
        self.assertEqual(
            self.evaluate(order=order).reason, "recipient_not_allowed"
        )

    def test_disallowed_action_is_blocked(self):
        self.assertEqual(
            self.evaluate(action="delete_resources").reason,
            "action_not_allowed",
        )

    def test_missing_policy_blocks_purchase(self):
        self.assertEqual(
            self.evaluate(policy=None).reason, "policy_missing"
        )

    def test_invalid_money_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            replace(self.policy, total_budget_units=1.5)


if __name__ == "__main__":
    unittest.main()
