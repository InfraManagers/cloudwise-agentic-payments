"""Testes da API com identidades e disponibilidade controladas."""

import json
import os
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from seller.access import require_principal
from seller.app import app, get_order_service
from seller.catalog import build_catalog
from seller.orders import OrderService, Principal

ROOT = Path(__file__).resolve().parents[2]


def load_request():
    path = ROOT / "contracts/examples/order-request.json"
    return json.loads(path.read_text(encoding="utf-8"))


class OrdersAPITest(unittest.TestCase):
    def setUp(self):
        initializer = patch("seller.app.initialize_order_services")
        initializer.start()
        self.addCleanup(initializer.stop)

    def test_requests_are_blocked_without_authentication(self):
        with patch.dict(os.environ, {"SELLER_ADDRESS": ""}):
            with TestClient(app) as client:
                response = client.post(
                    "/orders",
                    json=load_request(),
                    headers={
                        "Idempotency-Key": "blocked-001",
                        "X-Company-Id": "company-alpha",
                        "X-User-Id": "user-luis",
                    },
                )
                self.assertEqual(response.status_code, 401)

                response = client.get("/orders/unknown")
                self.assertEqual(response.status_code, 401)

                self.assertEqual(client.get("/offers").status_code, 200)

    def test_order_creation_idempotency_and_company_isolation(self):
        with patch.dict(os.environ, {"SELLER_ADDRESS": ""}):
            offers = {
                offer["offer_id"]: offer
                for offer in build_catalog()
            }

            # Apenas a cópia usada pelo serviço de teste fica disponível.
            for offer in offers.values():
                offer["available"] = True

            identity = {
                "principal": Principal("company-alpha", "user-luis")
            }

            service = OrderService(
                offers=offers,
                can_access_task=lambda principal, task_id: (
                    principal.company_id == "company-alpha"
                    and task_id == "task-alpha-001"
                ),
            )

            overrides = {
                require_principal: lambda: identity["principal"],
                get_order_service: lambda: service,
            }

            with patch.dict(app.dependency_overrides, overrides):
                with TestClient(app) as client:
                    payload = load_request()
                    headers = {"Idempotency-Key": "order-api-001"}

                    response = client.post(
                        "/orders",
                        json=payload,
                        headers=headers,
                    )
                    self.assertEqual(response.status_code, 201)
                    order = response.json()
                    self.assertEqual(
                        order["status"], "awaiting_authorization"
                    )
                    self.assertIsNone(order["payment_id"])

                    repeated = client.post(
                        "/orders",
                        json=payload,
                        headers=headers,
                    )
                    self.assertEqual(repeated.status_code, 200)
                    self.assertEqual(
                        repeated.json()["order_id"], order["order_id"]
                    )

                    changed = deepcopy(payload)
                    changed["resource_id"] = "another-resource"
                    conflict = client.post(
                        "/orders",
                        json=changed,
                        headers=headers,
                    )
                    self.assertEqual(conflict.status_code, 409)

                    loaded = client.get(
                        "/orders/" + order["order_id"]
                    )
                    self.assertEqual(loaded.status_code, 200)
                    self.assertEqual(
                        loaded.json()["order_id"], order["order_id"]
                    )

                    missing_header = client.post(
                        "/orders",
                        json=payload,
                    )
                    self.assertEqual(missing_header.status_code, 422)

                    incompatible = deepcopy(payload)
                    incompatible["offer_id"] = "ec2-08"
                    rejected = client.post(
                        "/orders",
                        json=incompatible,
                        headers={"Idempotency-Key": "small-api-001"},
                    )
                    self.assertEqual(rejected.status_code, 422)

                    identity["principal"] = Principal(
                        "company-beta", "user-beta"
                    )
                    forbidden = client.get(
                        "/orders/" + order["order_id"]
                    )
                    self.assertEqual(forbidden.status_code, 404)


if __name__ == "__main__":
    unittest.main()
