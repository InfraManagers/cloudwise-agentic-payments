"""Catálogo fictício de planos de adequação de hospedagem AWS."""

import json
import os
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "contracts" / "offer.schema.json"

# Endereço ilustrativo usado somente quando a compra está desativada.
EXAMPLE_RECIPIENT = "0x1111111111111111111111111111111111111111"


def build_catalog() -> list[dict[str, Any]]:
    recipient = os.environ.get("SELLER_ADDRESS", "").strip()

    if recipient.lower() == EXAMPLE_RECIPIENT.lower():
        raise ValueError(
            "SELLER_ADDRESS não pode usar o destinatário ilustrativo."
        )

    available = bool(recipient)

    with SCHEMA_PATH.open(encoding="utf-8") as file:
        schema = json.load(file)

    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)

    configurations = [
        ("ec2-08", 8, 50000),
        ("ec2-16", 16, 72000),
        ("ec2-32", 32, 90000),
    ]

    offers = []

    for offer_id, memory_gib, monthly_cost in configurations:
        offer = {
            "offer_id": offer_id,
            "version": 1,
            "title": (
                f"Plano de adequação EC2 para {memory_gib} GiB de memória"
            ),
            "provider": "AWS",
            "category": "hosting",
            "service": "EC2",
            "target_configuration": {
                "vcpu": 8,
                "memory_gib": memory_gib,
                "storage_gib": 100,
            },
            "requirements": [
                "Validar capacidade e margem de segurança da aplicação.",
                "Confirmar compatibilidade da configuração proposta.",
                "Planejar manutenção e procedimentos de reversão.",
            ],
            "estimated_monthly_cost_brl_cents": monthly_cost,
            "payment_terms": {
                "network": "eip155:84532",
                "asset": "0x036CbD53842c5426634e7929541eC2318f3dCF7e",
                "amount_units": "1000000",
                "recipient": recipient or EXAMPLE_RECIPIENT,
            },
            "available": available,
            "delivery_description": (
                "Plano personalizado com configuração recomendada, "
                "economia estimada, restrições, validações e "
                "procedimentos propostos de adequação."
            ),
        }

        validator.validate(offer)
        offers.append(offer)

    return offers
