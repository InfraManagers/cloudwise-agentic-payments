"""Assinatura restrita a pedidos e autorizações persistidos."""

from uuid import UUID

from payments.checkout import CheckoutError
from payments.checkout_signing import create_checkout_payload
from payments.signature import BUYER
from seller.orders import Principal


class SigningRuntimeError(CheckoutError):
    pass


def validate_request(request):
    required = {"access_token", "order_id", "authorization_id"}

    if not isinstance(request, dict) or set(request) != required:
        raise SigningRuntimeError(422, "invalid_signing_request")

    token = request["access_token"]
    if (
        not isinstance(token, str)
        or not token.strip()
        or len(token) > 16384
    ):
        raise SigningRuntimeError(401, "invalid_access_token")

    for field in ("order_id", "authorization_id"):
        value = request[field]
        if not isinstance(value, str) or len(value) != 36:
            raise SigningRuntimeError(422, "invalid_identifier")
        try:
            canonical = str(UUID(value))
        except ValueError:
            raise SigningRuntimeError(
                422, "invalid_identifier"
            ) from None
        if value != canonical:
            raise SigningRuntimeError(422, "invalid_identifier")

    return token, request["order_id"], request["authorization_id"]


class SigningRuntime:
    def __init__(
        self,
        checkout_service,
        resolve_principal,
        key_factory,
        *,
        expected_buyer=BUYER,
    ):
        self.checkout = checkout_service
        self.resolve_principal = resolve_principal
        self.key_factory = key_factory
        self.expected_buyer = expected_buyer

    def sign(self, request):
        token, order_id, authorization_id = validate_request(request)

        # A identidade é resolvida pelo autenticador do runtime.
        # Não aceitamos empresa ou usuário enviados no pedido.
        principal = self.resolve_principal(token)
        if not isinstance(principal, Principal):
            raise SigningRuntimeError(
                503, "identity_integration_unavailable"
            )

        # Exige uma tentativa já persistida pelo fluxo autorizado.
        checkout = self.checkout.get(principal, order_id)
        payment = checkout["payment"]

        if (
            payment["order_id"] != order_id
            or payment["company_id"] != principal.company_id
            or payment["authorization_id"] != authorization_id
        ):
            raise SigningRuntimeError(
                403, "authorization_not_bound_to_checkout"
            )

        if checkout["phase"] != "prepared":
            raise SigningRuntimeError(
                409, "existing_payment_requires_recovery"
            )

        payload = create_checkout_payload(
            self.checkout,
            principal,
            order_id,
            authorization_id,
            self.key_factory,
            expected_buyer=self.expected_buyer,
        )

        # O token não faz parte da resposta.
        return {
            "order_id": order_id,
            "authorization_id": authorization_id,
            "payment_id": payment["payment_id"],
            "payload": payload.model_dump(
                mode="json", by_alias=True, exclude_none=True
            ),
        }
