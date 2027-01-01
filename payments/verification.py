"""Verificação independente da transferência registrada no checkout."""

from web3 import Web3
from web3.exceptions import TransactionNotFound

from payments.authorization import fingerprint
from payments.checkout import CheckoutError
from payments.signature import BUYER, REDE, SELLER, USDC


class PaymentVerificationError(CheckoutError):
    pass


def payment_binding(checkout):
    payment = checkout["payment"]
    return fingerprint({
        "payment_id": payment["payment_id"],
        "company_id": payment["company_id"],
        "order_id": payment["order_id"],
        "authorization_id": payment["authorization_id"],
        "payment_terms": payment["payment_terms"],
        "transaction_hash": payment["transaction_hash"],
        "transfer_authorization": checkout["transfer_authorization"],
        "order_binding": checkout["order_binding"],
    })


class EvmPaymentVerifier:
    def __init__(self, web3, *, minimum_confirmations=12):
        if (
            type(minimum_confirmations) is not int
            or minimum_confirmations < 1
        ):
            raise ValueError("Número de confirmações inválido.")
        self.web3 = web3
        self.minimum_confirmations = minimum_confirmations

    def verify(self, checkout):
        payment = checkout["payment"]
        terms = payment["payment_terms"]
        transfer = checkout.get("transfer_authorization")
        transaction_hash = payment["transaction_hash"]

        if checkout["phase"] != "submitted" or not transaction_hash:
            raise PaymentVerificationError(409, "payment_not_submitted")

        if (
            terms["network"] != REDE
            or terms["asset"].lower() != USDC.lower()
            or terms["recipient"].lower() != SELLER.lower()
            or not transfer
            or transfer["payer"].lower() != BUYER.lower()
            or transfer["recipient"].lower()
            != terms["recipient"].lower()
            or transfer["amount_units"] != terms["amount_units"]
            or int(terms["amount_units"]) <= 0
        ):
            raise PaymentVerificationError(409, "payment_terms_mismatch")

        if self.web3.eth.chain_id != 84532:
            raise PaymentVerificationError(409, "wrong_rpc_network")

        try:
            receipt = self.web3.eth.get_transaction_receipt(
                transaction_hash
            )
        except TransactionNotFound:
            raise PaymentVerificationError(
                409, "payment_not_mined"
            ) from None

        if (
            receipt["status"] != 1
            or Web3.to_hex(receipt["transactionHash"]).lower()
            != transaction_hash.lower()
        ):
            raise PaymentVerificationError(
                409, "transaction_not_successful"
            )

        block = self.web3.eth.get_block(receipt["blockNumber"])
        if bytes(block["hash"]) != bytes(receipt["blockHash"]):
            raise PaymentVerificationError(409, "transaction_reorganized")

        confirmations = (
            self.web3.eth.block_number - receipt["blockNumber"] + 1
        )
        if confirmations < self.minimum_confirmations:
            raise PaymentVerificationError(
                409, "insufficient_confirmations"
            )

        if not (
            transfer["valid_after"]
            < block["timestamp"]
            < transfer["valid_before"]
        ):
            raise PaymentVerificationError(
                409, "transaction_outside_authorization_window"
            )

        payer_topic = bytes.fromhex(BUYER[2:]).rjust(32, b"\x00")
        recipient_topic = bytes.fromhex(
            terms["recipient"][2:]
        ).rjust(32, b"\x00")
        nonce = bytes.fromhex(transfer["nonce"][2:])

        transfer_event = bytes(Web3.keccak(
            text="Transfer(address,address,uint256)"
        ))
        authorization_event = bytes(Web3.keccak(
            text="AuthorizationUsed(address,bytes32)"
        ))
        matching_transfers = 0
        matching_authorizations = 0

        for event in receipt["logs"]:
            if event["address"].lower() != terms["asset"].lower():
                continue
            topics = [bytes(topic) for topic in event["topics"]]
            if (
                topics == [
                    transfer_event, payer_topic, recipient_topic
                ]
                and int.from_bytes(bytes(event["data"]), "big")
                == int(terms["amount_units"])
            ):
                matching_transfers += 1
            if topics == [
                authorization_event, payer_topic, nonce
            ]:
                matching_authorizations += 1

        if (
            matching_transfers != 1
            or matching_authorizations != 1
        ):
            raise PaymentVerificationError(
                409, "authorized_transfer_not_proven"
            )

        return {
            "payment_binding": payment_binding(checkout),
            "transaction_hash": transaction_hash.lower(),
            "network": REDE,
            "block_number": receipt["blockNumber"],
            "block_hash": Web3.to_hex(receipt["blockHash"]),
            "block_timestamp": block["timestamp"],
            "confirmations": confirmations,
        }
