"""Tests for payment recovery without duplicate submission."""

from copy import deepcopy
from unittest.mock import Mock

import pytest
from web3 import Web3

from payments.checkout import CheckoutError
from payments.fulfillment import FulfillmentService
from payments.signature import BUYER, REDE, SELLER, USDC
from seller.orders import Principal
from seller.payment_recovery import RecoverableFulfillmentService


TX_HASH = "0x" + "33" * 32
NONCE = "0x" + "11" * 32


@pytest.fixture
def context():
    service = RecoverableFulfillmentService.__new__(
        RecoverableFulfillmentService
    )

    service.checkout = Mock()
    service.verifier = Mock()

    principal = Principal("company-alpha", "user-alpha")

    checkout = {
        "phase": "submitting",
        "submission_started_at": "2027-01-01T12:00:00+00:00",
        "payment": {
            "transaction_hash": None,
            "payment_terms": {
                "network": REDE,
                "asset": USDC,
                "recipient": SELLER,
                "amount_units": "1000000",
            },
        },
        "transfer_authorization": {
            "payer": BUYER,
            "recipient": SELLER,
            "amount_units": "1000000",
            "nonce": NONCE,
        },
    }

    service.checkout.get.return_value = checkout

    eth = service.verifier.web3.eth
    eth.chain_id = 84532
    eth.block_number = 1500
    eth.get_logs.return_value = [
        {"transactionHash": bytes.fromhex(TX_HASH[2:])}
    ]

    service._find_start_block = Mock(return_value=1000)

    return service, principal, checkout, eth


def test_recover_transaction_by_nonce(context, monkeypatch):
    service, principal, checkout, eth = context

    confirm = Mock(return_value={"status": "confirmed"})
    monkeypatch.setattr(FulfillmentService, "confirm", confirm)

    result = service.confirm(principal, "order-alpha")

    assert result["status"] == "confirmed"

    candidate = deepcopy(checkout)
    candidate["phase"] = "submitted"
    candidate["payment"]["transaction_hash"] = TX_HASH

    service.verifier.verify.assert_called_once_with(candidate)

    service.checkout.record_transaction.assert_called_once_with(
        principal, "order-alpha", TX_HASH
    )

    confirm.assert_called_once_with(principal, "order-alpha")

    query = eth.get_logs.call_args.args[0]

    assert query["address"] == USDC
    assert query["topics"] == [
        Web3.to_hex(
            Web3.keccak(text="AuthorizationUsed(address,bytes32)")
        ),
        "0x" + BUYER[2:].lower().rjust(64, "0"),
        NONCE,
    ]

    assert checkout["payment"]["transaction_hash"] is None


def test_missing_transaction_remains_pending(context):
    service, principal, _, eth = context
    eth.get_logs.return_value = []

    with pytest.raises(
        CheckoutError, match="payment_reconciliation_pending"
    ):
        service.confirm(principal, "order-alpha")

    service.checkout.record_transaction.assert_not_called()
    service.verifier.verify.assert_not_called()


def test_ambiguous_transactions_are_blocked(context):
    service, principal, _, eth = context

    eth.get_logs.return_value.append(
        {"transactionHash": bytes.fromhex("44" * 32)}
    )

    with pytest.raises(
        CheckoutError, match="ambiguous_reconciliation"
    ):
        service.confirm(principal, "order-alpha")

    service.checkout.record_transaction.assert_not_called()


def test_wrong_network_is_blocked(context):
    service, principal, _, eth = context
    eth.chain_id = 1

    with pytest.raises(
        CheckoutError, match="recovery_binding_mismatch"
    ):
        service.confirm(principal, "order-alpha")

    eth.get_logs.assert_not_called()
    service.checkout.record_transaction.assert_not_called()


def test_unverified_transaction_is_not_persisted(context):
    service, principal, _, _ = context

    service.verifier.verify.side_effect = CheckoutError(
        409, "insufficient_confirmations"
    )

    with pytest.raises(
        CheckoutError, match="insufficient_confirmations"
    ):
        service.confirm(principal, "order-alpha")

    service.checkout.record_transaction.assert_not_called()


def test_scan_limit_requires_manual_reconciliation(context):
    service, principal, _, eth = context
    eth.block_number = 25000

    with pytest.raises(
        CheckoutError, match="manual_reconciliation_required"
    ):
        service.confirm(principal, "order-alpha")

    eth.get_logs.assert_not_called()
    service.checkout.record_transaction.assert_not_called()


@pytest.mark.parametrize(
    "phase", ["submitted", "confirmed"]
)
def test_existing_hash_uses_original_confirmation(
    context, monkeypatch, phase
):
    service, principal, checkout, eth = context

    checkout["phase"] = phase
    checkout["payment"]["transaction_hash"] = TX_HASH

    confirm = Mock(return_value={"status": "confirmed"})
    monkeypatch.setattr(FulfillmentService, "confirm", confirm)

    assert service.confirm(
        principal, "order-alpha"
    )["status"] == "confirmed"

    confirm.assert_called_once_with(principal, "order-alpha")
    eth.get_logs.assert_not_called()
    service.checkout.record_transaction.assert_not_called()


def test_rpc_failure_does_not_persist_transaction(context):
    service, principal, _, eth = context
    eth.get_logs.side_effect = ConnectionError("RPC unavailable")

    with pytest.raises(ConnectionError):
        service.confirm(principal, "order-alpha")

    service.checkout.record_transaction.assert_not_called()


def test_binary_search_locates_start_block(context):
    service, _, _, eth = context

    eth.get_block.side_effect = lambda number: {
        "timestamp": number * 2
    }

    result = RecoverableFulfillmentService._find_start_block(
        service, 2000, 1500
    )

    assert result == 999
    assert eth.get_block.call_count <= 12
