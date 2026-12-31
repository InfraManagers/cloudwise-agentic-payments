"""Regras de criação e consulta de pedidos com armazenamento separado."""

import json
import re
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from seller.repository import MemoryOrderRepository

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_ID = "https://cloudwise.invalid/contracts/transaction.schema.json"


class OrderError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class Principal:
    """Identidade que deverá ser fornecida pela integração autenticada."""

    company_id: str
    user_id: str

    def __post_init__(self):
        if not self.company_id.strip() or not self.user_id.strip():
            raise ValueError("Empresa e usuário são obrigatórios.")


class OrderService:
    def __init__(
        self,
        offers: dict[str, dict[str, Any]],
        can_access_task: Callable[[Principal, str], bool],
        repository=None,
    ):
        self._offers = deepcopy(offers)
        self._can_access_task = can_access_task
        self._repository = (
            repository if repository is not None
            else MemoryOrderRepository()
        )
        self._lock = Lock()

        contracts = ROOT / "contracts"
        offer_schema = json.loads(
            (contracts / "offer.schema.json").read_text(encoding="utf-8")
        )
        transaction_schema = json.loads(
            (contracts / "transaction.schema.json").read_text(encoding="utf-8")
        )

        registry = Registry().with_resources([
            (
                "https://cloudwise.invalid/contracts/offer.schema.json",
                Resource.from_contents(offer_schema),
            ),
            (SCHEMA_ID, Resource.from_contents(transaction_schema)),
        ])

        checker = FormatChecker()
        if checker.conforms("ontem", "date-time"):
            raise RuntimeError("Validação de datas indisponível.")

        self._request_validator = Draft202012Validator(
            {"$ref": SCHEMA_ID + "#/$defs/OrderRequest"},
            registry=registry,
            format_checker=checker,
        )
        self._order_validator = Draft202012Validator(
            {"$ref": SCHEMA_ID + "#/$defs/Order"},
            registry=registry,
            format_checker=checker,
        )

    def create(
        self,
        principal: Principal,
        payload: dict[str, Any],
        idempotency_key: str,
    ) -> tuple[dict[str, Any], bool]:
        """Retorna o pedido e indica se ele foi criado nesta chamada."""

        if not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", idempotency_key):
            raise OrderError(422, "Idempotency-Key inválida.")

        payload = deepcopy(payload)

        if not self._request_validator.is_valid(payload):
            raise OrderError(422, "Dados do pedido inválidos ou incompletos.")

        if not self._can_access_task(principal, payload["task_id"]):
            raise OrderError(404, "Tarefa não encontrada.")

        fingerprint = json.dumps(
            {"user_id": principal.user_id, "payload": payload},
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        fingerprint = sha256(fingerprint.encode("utf-8")).hexdigest()

        with self._lock:
            previous = self._repository.find(
                principal.company_id, idempotency_key
            )
            if previous is not None:
                return self._replay(
                    principal.company_id, fingerprint, previous
                )

            offer = self._offers.get(payload["offer_id"])
            if offer is None:
                raise OrderError(404, "Oferta não encontrada.")

            if not offer["available"]:
                raise OrderError(409, "Oferta indisponível para contratação.")

            if offer["version"] != payload["offer_version"]:
                raise OrderError(409, "Versão da oferta desatualizada.")

            self._check_capacity(payload["assessment"], offer)

            now = datetime.now(UTC)
            order = {
                "order_id": str(uuid4()),
                "company_id": principal.company_id,
                "user_id": principal.user_id,
                "task_id": payload["task_id"],
                "resource_id": payload["resource_id"],
                "assessment": payload["assessment"],
                "offer_snapshot": deepcopy(offer),
                "status": "awaiting_authorization",
                "created_at": now.isoformat(),
                "expires_at": (now + timedelta(minutes=30)).isoformat(),
                "payment_id": None,
                "delivery_id": None,
            }

            self._order_validator.validate(order)
            inserted = self._repository.insert(
                order, idempotency_key, fingerprint
            )
            if not inserted:
                previous = self._repository.find(
                    principal.company_id, idempotency_key
                )
                return self._replay(
                    principal.company_id, fingerprint, previous
                )

            return deepcopy(order), True

    def get(self, principal: Principal, order_id: str) -> dict[str, Any]:
        with self._lock:
            order = self._repository.get(principal.company_id, order_id)
            if order is None or order["company_id"] != principal.company_id:
                raise OrderError(404, "Pedido não encontrado.")
            return deepcopy(order)

    def _replay(self, company_id, fingerprint, previous):
        if previous is None:
            raise OrderError(503, "Não foi possível recuperar a gravação.")

        previous_fingerprint, order_id = previous
        if previous_fingerprint != fingerprint:
            raise OrderError(
                409,
                "Idempotency-Key já utilizada com dados diferentes.",
            )

        order = self._repository.get(company_id, order_id)
        if order is None:
            raise OrderError(503, "Pedido persistido não pôde ser recuperado.")

        return deepcopy(order), False

    @staticmethod
    def _check_capacity(assessment: dict, offer: dict) -> None:
        utilization = assessment["utilization"]

        start = datetime.fromisoformat(
            utilization["period_start"].replace("Z", "+00:00")
        )
        end = datetime.fromisoformat(
            utilization["period_end"].replace("Z", "+00:00")
        )
        if start >= end:
            raise OrderError(422, "Período de utilização inválido.")

        metrics = {
            "vcpu": "peak_vcpu_used",
            "memory_gib": "peak_memory_gib_used",
            "storage_gib": "peak_storage_gib_used",
        }

        for capacity, metric in metrics.items():
            peak = utilization[metric]
            current = assessment["current_configuration"][capacity]
            minimum = assessment["minimum_requirements"][capacity]
            target = offer["target_configuration"][capacity]

            if peak > current:
                raise OrderError(
                    422,
                    f"Utilização inconsistente com a capacidade atual: {capacity}.",
                )

            if target < minimum or target < peak:
                raise OrderError(
                    422,
                    f"Oferta com capacidade insuficiente: {capacity}.",
                )
