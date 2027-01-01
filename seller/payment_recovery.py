"""Recover submitted payments without creating another transaction."""

from copy import deepcopy
from datetime import datetime

from web3 import Web3

from payments.checkout import CheckoutError
from payments.fulfillment import FulfillmentService
from payments.signature import BUYER, REDE, SELLER, USDC


class RecoverableFulfillmentService(FulfillmentService):
    MAX_SCAN_BLOCKS = 20_000
    BLOCK_BATCH_SIZE = 1_000
    CLOCK_MARGIN_SECONDS = 120

    def _find_start_block(self, timestamp, latest):
        web3 = self.verifier.web3
        low, high = 0, latest

        while low < high:
            middle = (low + high) // 2
            block = web3.eth.get_block(middle)

            if block["timestamp"] < timestamp:
                low = middle + 1
            else:
                high = middle

        return max(0, low - 1)

    def _find_transaction(self, checkout):
        web3 = self.verifier.web3
        payment = checkout["payment"]
        terms = payment["payment_terms"]
        transfer = checkout.get("transfer_authorization")

        if (
            web3.eth.chain_id != 84532
            or terms["network"] != REDE
            or terms["asset"].lower() != USDC.lower()
            or terms["recipient"].lower() != SELLER.lower()
            or not transfer
            or transfer["payer"].lower() != BUYER.lower()
            or transfer["recipient"].lower() != terms["recipient"].lower()
            or transfer["amount_units"] != terms["amount_units"]
        ):
            raise CheckoutError(409, "recovery_binding_mismatch")

        submitted_at = datetime.fromisoformat(
            checkout["submission_started_at"]
        )

        if submitted_at.tzinfo is None:
            raise CheckoutError(409, "invalid_submission_timestamp")

        timestamp = (
            int(submitted_at.timestamp()) - self.CLOCK_MARGIN_SECONDS
        )

        latest = web3.eth.block_number
        start = self._find_start_block(timestamp, latest)

        if latest - start > self.MAX_SCAN_BLOCKS:
            raise CheckoutError(409, "manual_reconciliation_required")

        topics = [
            Web3.to_hex(
                Web3.keccak(text="AuthorizationUsed(address,bytes32)")
            ),
            "0x" + BUYER[2:].lower().rjust(64, "0"),
            transfer["nonce"],
        ]

        transactions = set()

        for first in range(start, latest + 1, self.BLOCK_BATCH_SIZE):
            events = web3.eth.get_logs({
                "address": USDC,
                "fromBlock": first,
                "toBlock": min(
                    first + self.BLOCK_BATCH_SIZE - 1,
                    latest,
                ),
                "topics": topics,
            })

            transactions.update(
                Web3.to_hex(event["transactionHash"]).lower()
                for event in events
            )

        if len(transactions) > 1:
            raise CheckoutError(409, "ambiguous_reconciliation")

        return next(iter(transactions), None)

    def confirm(self, principal, order_id):
        checkout = self.checkout.get(principal, order_id)

        if checkout["phase"] != "submitting":
            return super().confirm(principal, order_id)

        transaction_hash = self._find_transaction(checkout)

        if transaction_hash is None:
            raise CheckoutError(409, "payment_reconciliation_pending")

        candidate = deepcopy(checkout)
        candidate["phase"] = "submitted"
        candidate["payment"]["transaction_hash"] = transaction_hash

        # Verify independently before persisting the recovered hash.
        self.verifier.verify(candidate)

        try:
            self.checkout.record_transaction(
                principal,
                order_id,
                transaction_hash,
            )
        except CheckoutError:
            latest = self.checkout.get(principal, order_id)

            if (
                latest["phase"] not in {"submitted", "confirmed"}
                or latest["payment"]["transaction_hash"]
                != transaction_hash
            ):
                raise

        return super().confirm(principal, order_id)
