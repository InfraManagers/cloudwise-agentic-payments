import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError
from referencing import Registry, Resource

CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "contracts"

OFFER_URI = "https://cloudwise.invalid/contracts/offer.schema.json"
TRANSACTION_URI = "https://cloudwise.invalid/contracts/transaction.schema.json"

CONTRACT_NAMES = (
    "Offer",
    "Configuration",
    "Assessment",
    "OrderRequest",
    "PaymentTerms",
    "Order",
    "Authorization",
    "Payment",
    "Delivery",
    "Receipt",
)


class ContractValidationError(ValueError):
    """Raised when a payload violates a shared contract."""


@lru_cache(maxsize=1)
def get_validators() -> dict[str, Draft202012Validator]:
    offer_schema = json.loads((CONTRACTS_DIR / "offer.schema.json").read_text(encoding="utf-8-sig"))
    transaction_schema = json.loads(
        (CONTRACTS_DIR / "transaction.schema.json").read_text(encoding="utf-8-sig")
    )

    Draft202012Validator.check_schema(offer_schema)
    Draft202012Validator.check_schema(transaction_schema)

    registry = Registry().with_resources(
        [
            (OFFER_URI, Resource.from_contents(offer_schema)),
            (TRANSACTION_URI, Resource.from_contents(transaction_schema)),
        ]
    )

    validators = {
        "Offer": Draft202012Validator(
            offer_schema,
            registry=registry,
            format_checker=FormatChecker(),
        )
    }

    for name in CONTRACT_NAMES[1:]:
        if name not in transaction_schema["$defs"]:
            raise RuntimeError(f"Missing contract definition: {name}")

        validators[name] = Draft202012Validator(
            {"$ref": f"{TRANSACTION_URI}#/$defs/{name}"},
            registry=registry,
            format_checker=FormatChecker(),
        )

    return validators


def validate_contract(name: str, payload: Any) -> None:
    validators = get_validators()

    if name not in validators:
        raise ValueError(f"Unknown contract: {name}")

    try:
        validators[name].validate(payload)
    except ValidationError as exc:
        path = ".".join(str(part) for part in exc.absolute_path)
        location = path or "$"

        raise ContractValidationError(f"Invalid {name} at {location}: {exc.validator}") from None
