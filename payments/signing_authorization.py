"""Consumo atômico da autorização antes da assinatura."""

import re
from copy import deepcopy
from datetime import datetime

from payments.authorization import AuthorizationError, AuthorizationService


class SigningAuthorizationService(AuthorizationService):
    def claim_for_signing(
        self,
        principal,
        authorization_id,
        payment_id,
        transfer,
        *,
        expected_payer,
    ):
        if (
            not isinstance(payment_id, str)
            or not re.fullmatch(r"[A-Za-z0-9._:-]{1,200}", payment_id)
        ):
            raise AuthorizationError(422, "invalid_payment_id")

        required = {
            "payer", "recipient", "amount_units",
            "nonce", "valid_after", "valid_before",
        }
        if not isinstance(transfer, dict) or set(transfer) != required:
            raise AuthorizationError(422, "invalid_transfer")

        if (
            not isinstance(expected_payer, str)
            or not re.fullmatch(r"0x[0-9a-fA-F]{40}", expected_payer)
            or expected_payer.lower() == "0x" + "0" * 40
        ):
            raise AuthorizationError(422, "invalid_payer")

        transfer = deepcopy(transfer)

        def operation(policy, state, current):
            entry = self._entry(state, authorization_id)
            authorization = entry["authorization"]

            if entry["reservation_state"] in {"claimed", "settled"}:
                raise AuthorizationError(409, "signature_already_claimed")

            order = self._order(principal, authorization["order_id"])
            self._check_binding(entry, policy, order, current)
            self._evaluate(
                principal, policy, state, order, current, entry
            )

            if (
                authorization["status"] != "approved"
                or entry["reservation_state"] != "reserved"
            ):
                raise AuthorizationError(403, "approval_required")

            if (
                authorization["human_approval_required"]
                and authorization["approved_by"] != policy.owner_user_id
            ):
                raise AuthorizationError(403, "human_approval_missing")

            terms = authorization["payment_terms"]
            if (
                not isinstance(transfer["payer"], str)
                or transfer["payer"].lower() != expected_payer.lower()
                or not isinstance(transfer["recipient"], str)
                or transfer["recipient"].lower() != terms["recipient"].lower()
                or transfer["amount_units"] != terms["amount_units"]
            ):
                raise AuthorizationError(403, "transfer_not_authorized")

            nonce = transfer["nonce"]
            if (
                not isinstance(nonce, str)
                or not re.fullmatch(r"0x[0-9a-fA-F]{64}", nonce)
            ):
                raise AuthorizationError(422, "invalid_nonce")

            expires_at = datetime.fromisoformat(
                authorization["expires_at"].replace("Z", "+00:00")
            )
            if (
                type(transfer["valid_after"]) is not int
                or transfer["valid_after"] != 0
                or type(transfer["valid_before"]) is not int
                or not (
                    current.timestamp()
                    < transfer["valid_before"]
                    <= int(expires_at.timestamp())
                )
            ):
                raise AuthorizationError(403, "transfer_validity_not_authorized")

            payment_index = state.setdefault("payment_index", {})
            if payment_id in payment_index:
                raise AuthorizationError(409, "payment_id_already_used")

            for other in state["authorizations"].values():
                previous = other.get("transfer_authorization")
                if (
                    previous
                    and previous["payer"].lower() == expected_payer.lower()
                    and previous["nonce"].lower() == nonce.lower()
                ):
                    raise AuthorizationError(409, "nonce_already_used")

            entry["reservation_state"] = "claimed"
            entry["payment_id"] = payment_id
            entry["transfer_authorization"] = transfer
            entry["claimed_at"] = current.isoformat()
            payment_index[payment_id] = authorization_id

            return {
                "authorization_id": authorization_id,
                "payment_id": payment_id,
                "order_id": authorization["order_id"],
                "reservation_state": "claimed",
                "transfer_authorization": transfer,
            }, True

        return self._run(principal, operation)

    def get_claim(self, principal, authorization_id):
        """Consulta a tentativa existente sem emitir outra assinatura."""

        def operation(policy, state, current):
            entry = self._entry(state, authorization_id)
            if entry["reservation_state"] not in {"claimed", "settled"}:
                raise AuthorizationError(409, "signature_not_claimed")

            return {
                "authorization": entry["authorization"],
                "payment_id": entry["payment_id"],
                "reservation_state": entry["reservation_state"],
                "transfer_authorization": entry["transfer_authorization"],
                "claimed_at": entry["claimed_at"],
            }, False

        return self._run(principal, operation)
