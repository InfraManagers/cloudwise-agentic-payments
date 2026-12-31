import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import boto3

from payments.authorization import AuthorizationError, AuthorizationService
from payments.authorization_store import (
    DynamoAuthorizationStore,
    MemoryAuthorizationStore,
)
from payments.policy import FinancialPolicy
from payments.signature import SELLER
from seller.orders import Principal

ROOT = Path(__file__).resolve().parents[2]


class AuthorizationTest(unittest.TestCase):
    def setUp(self):
        self.current = datetime.now(UTC)
        self.principal = Principal("auth-test-" + str(uuid4()), "user-owner")

        if os.environ.get("AUTH_TEST_DYNAMODB") == "1":
            client = boto3.client(
                "dynamodb",
                endpoint_url="http://dynamodb:8000",
                region_name="us-east-1",
                aws_access_key_id="local",
                aws_secret_access_key="local",
            )
            self.addCleanup(client.close)
            self.store = DynamoAuthorizationStore(client, "cloudwise-orders")
        else:
            self.store = MemoryAuthorizationStore()

        offer = json.loads(
            (ROOT / "contracts/examples/offer.json").read_text(
                encoding="utf-8"
            )
        )
        offer["available"] = True
        offer["payment_terms"]["recipient"] = SELLER

        assessment = json.loads(
            (ROOT / "contracts/examples/order-request.json").read_text(
                encoding="utf-8"
            )
        )["assessment"]

        self.orders = {
            "order-1": {
                "order_id": "order-1",
                "company_id": self.principal.company_id,
                "user_id": self.principal.user_id,
                "task_id": "task-alpha-001",
                "resource_id": "web-01",
                "assessment": assessment,
                "offer_snapshot": offer,
                "status": "awaiting_authorization",
                "created_at": self.current.isoformat(),
                "expires_at": (
                    self.current + timedelta(minutes=30)
                ).isoformat(),
                "payment_id": None,
                "delivery_id": None,
            }
        }

        self.policy = FinancialPolicy(
            company_id=self.principal.company_id,
            owner_user_id=self.principal.user_id,
            version="v1",
            budget_id="budget-v1",
            max_purchase_units=5_000_000,
            automatic_limit_units=1_000_000,
            total_budget_units=10_000_000,
            allowed_offer_ids=frozenset({"ec2-16"}),
            allowed_actions=frozenset({"purchase_optimization_plan"}),
            allowed_recipients=frozenset({SELLER}),
            valid_from=self.current - timedelta(hours=1),
            expires_at=self.current + timedelta(hours=1),
        )

        self.service = self.new_service()
        self.service.configure(self.principal)

    def new_service(self):
        return AuthorizationService(
            self.store,
            load_policy=lambda company_id: self.policy,
            load_order=lambda principal, order_id: deepcopy(
                self.orders.get(order_id)
            ),
            can_access_task=lambda principal, task_id: (
                principal == self.principal and task_id == "task-alpha-001"
            ),
            clock=lambda: self.current,
        )

    def test_automatic_approval_reserves_once(self):
        first = self.service.issue(self.principal, "order-1")
        second = self.service.issue(self.principal, "order-1")
        self.assertEqual(first["status"], "approved")
        self.assertEqual(
            first["authorization_id"], second["authorization_id"]
        )
        self.assertEqual(
            self.service.budget(self.principal)["reserved_units"], 1_000_000
        )

    def test_human_approval_is_required_and_idempotent(self):
        self.policy = replace(
            self.policy, version="v2", automatic_limit_units=500_000
        )
        self.service.configure(self.principal)

        pending = self.service.issue(self.principal, "order-1")
        self.assertEqual(pending["status"], "awaiting_approval")
        self.assertEqual(
            self.service.budget(self.principal)["reserved_units"], 0
        )
        with self.assertRaises(AuthorizationError):
            self.service.validate(self.principal, pending["authorization_id"])

        approved = self.service.approve(
            self.principal, pending["authorization_id"]
        )
        self.service.approve(self.principal, pending["authorization_id"])

        self.assertEqual(approved["approved_by"], self.principal.user_id)
        self.assertEqual(
            self.service.budget(self.principal)["reserved_units"], 1_000_000
        )
        self.service.validate(self.principal, pending["authorization_id"])

    def test_changed_order_invalidates_authorization(self):
        authorization = self.service.issue(self.principal, "order-1")
        self.orders["order-1"]["offer_snapshot"]["payment_terms"][
            "amount_units"
        ] = "2000000"

        with self.assertRaises(AuthorizationError) as caught:
            self.service.validate(
                self.principal, authorization["authorization_id"]
            )
        self.assertEqual(caught.exception.reason, "order_changed")

    def test_changed_policy_invalidates_authorization(self):
        authorization = self.service.issue(self.principal, "order-1")
        self.policy = replace(
            self.policy, version="v2", automatic_limit_units=500_000
        )
        self.service.configure(self.principal)

        with self.assertRaises(AuthorizationError) as caught:
            self.service.validate(
                self.principal, authorization["authorization_id"]
            )
        self.assertEqual(caught.exception.reason, "policy_changed")

    def test_expired_authorization_is_rejected(self):
        authorization = self.service.issue(self.principal, "order-1")
        self.current += timedelta(minutes=16)

        with self.assertRaises(AuthorizationError) as caught:
            self.service.validate(
                self.principal, authorization["authorization_id"]
            )
        self.assertEqual(caught.exception.reason, "authorization_expired")

    def test_another_user_cannot_approve(self):
        authorization = self.service.issue(self.principal, "order-1")
        other = Principal(self.principal.company_id, "another-user")

        with self.assertRaises(AuthorizationError):
            self.service.approve(other, authorization["authorization_id"])

    def test_revocation_releases_reservation_once(self):
        authorization = self.service.issue(self.principal, "order-1")
        self.service.revoke(self.principal, authorization["authorization_id"])
        self.service.revoke(self.principal, authorization["authorization_id"])
        self.assertEqual(
            self.service.budget(self.principal)["reserved_units"], 0
        )

    def test_new_service_recovers_authorization(self):
        authorization = self.service.issue(self.principal, "order-1")
        recovered = self.new_service().validate(
            self.principal, authorization["authorization_id"]
        )
        self.assertEqual(recovered, authorization)

    def test_concurrent_orders_cannot_exceed_budget(self):
        self.policy = replace(
            self.policy, version="v2", total_budget_units=1_000_000
        )
        self.service.configure(self.principal)
        self.orders["order-2"] = deepcopy(self.orders["order-1"])
        self.orders["order-2"]["order_id"] = "order-2"

        def issue(order_id):
            try:
                return self.new_service().issue(
                    self.principal, order_id
                )["status"]
            except AuthorizationError as error:
                return error.reason

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(issue, ["order-1", "order-2"]))

        self.assertEqual(results.count("approved"), 1)
        self.assertEqual(results.count("insufficient_budget"), 1)
        self.assertEqual(
            self.service.budget(self.principal)["reserved_units"], 1_000_000
        )


if __name__ == "__main__":
    unittest.main()
