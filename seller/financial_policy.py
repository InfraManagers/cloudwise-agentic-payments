"""Operator-controlled financial policies for the testnet MVP."""

import json
import os
from datetime import datetime

from payments.policy import FinancialPolicy, PURCHASE_ACTION
from payments.signature import SELLER


class FinancialPolicyProvider:
    def __init__(self):
        raw = os.environ.get("CLOUDWISE_FINANCIAL_POLICIES", "{}")
        entries = json.loads(raw)

        if not isinstance(entries, dict):
            raise ValueError("Invalid financial policy configuration.")

        self._policies = {}

        for company_id, entry in entries.items():
            policy = FinancialPolicy(
                company_id=company_id,
                owner_user_id=entry["owner_user_id"],
                version=entry["version"],
                budget_id=entry["budget_id"],
                max_purchase_units=entry["max_purchase_units"],
                automatic_limit_units=entry["automatic_limit_units"],
                total_budget_units=entry["total_budget_units"],
                allowed_offer_ids=frozenset({
                    "ec2-08", "ec2-16", "ec2-32"
                }),
                allowed_actions=frozenset({PURCHASE_ACTION}),
                allowed_recipients=frozenset({SELLER}),
                valid_from=datetime.fromisoformat(entry["valid_from"]),
                expires_at=datetime.fromisoformat(entry["expires_at"]),
            )

            self._policies[company_id] = policy

    def __call__(self, company_id):
        return self._policies.get(company_id)
