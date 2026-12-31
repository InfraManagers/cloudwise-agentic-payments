import json
from pathlib import Path
from typing import Any

import pytest

from buyer.models.contracts import (
    CONTRACT_NAMES,
    CONTRACTS_DIR,
    ContractValidationError,
    get_validators,
    validate_contract,
)


def load_example(filename: str) -> dict[str, Any]:
    path: Path = CONTRACTS_DIR / "examples" / filename
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    assert isinstance(payload, dict)
    return payload


def test_all_contracts_are_registered() -> None:
    assert set(get_validators()) == set(CONTRACT_NAMES)


def test_valid_offer() -> None:
    validate_contract("Offer", load_example("offer.json"))


def test_valid_order_request() -> None:
    validate_contract(
        "OrderRequest",
        load_example("order-request.json"),
    )


@pytest.mark.parametrize(
    "field",
    ["offer_id", "payment_terms", "available"],
)
def test_offer_missing_required_field(field: str) -> None:
    offer = load_example("offer.json")
    del offer[field]

    with pytest.raises(ContractValidationError):
        validate_contract("Offer", offer)


@pytest.mark.parametrize(
    "field",
    ["company_id", "user_id", "price", "recipient"],
)
def test_order_rejects_untrusted_fields(field: str) -> None:
    order = load_example("order-request.json")
    order[field] = "untrusted-value"

    with pytest.raises(ContractValidationError):
        validate_contract("OrderRequest", order)


@pytest.mark.parametrize(
    "amount",
    ["0", "-100", "1.5", 1000000],
)
def test_invalid_payment_amount(amount: str | int) -> None:
    offer = load_example("offer.json")
    terms = offer["payment_terms"]
    terms["amount_units"] = amount

    with pytest.raises(ContractValidationError):
        validate_contract("PaymentTerms", terms)


def test_wrong_payment_network() -> None:
    offer = load_example("offer.json")
    terms = offer["payment_terms"]
    terms["network"] = "eip155:1"

    with pytest.raises(ContractValidationError):
        validate_contract("PaymentTerms", terms)


def test_zero_payment_recipient() -> None:
    offer = load_example("offer.json")
    terms = offer["payment_terms"]
    terms["recipient"] = "0x" + "0" * 40

    with pytest.raises(ContractValidationError):
        validate_contract("PaymentTerms", terms)


def test_invalid_assessment_date() -> None:
    order = load_example("order-request.json")
    assessment = order["assessment"]
    assessment["utilization"]["period_start"] = "invalid-date"

    with pytest.raises(ContractValidationError):
        validate_contract("Assessment", assessment)


def test_unknown_contract() -> None:
    with pytest.raises(ValueError, match="Unknown contract"):
        validate_contract("Unknown", {})
