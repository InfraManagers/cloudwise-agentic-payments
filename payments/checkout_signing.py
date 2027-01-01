"""Preparação da assinatura x402 para uma tentativa persistida."""

from x402 import x402ClientSync
from x402.mechanisms.evm.exact import register_exact_evm_client
from x402.schemas import PaymentRequired, PaymentRequirements

from payments.authorized_signer import AuthorizedKmsSigner
from payments.checkout import CheckoutError
from payments.signature import BUYER, REDE


def create_checkout_payload(
    checkout_service,
    principal,
    order_id,
    authorization_id,
    key_factory,
    *,
    expected_buyer=BUYER,
):
    """Uso interno de Payments; não deve ser exposto como assinatura livre."""
    checkout = checkout_service.prepare(
        principal, order_id, authorization_id
    )

    if checkout["phase"] != "prepared":
        raise CheckoutError(409, "existing_payment_requires_recovery")

    # Revalida antes de abrir o cliente KMS.
    checkout_service.authorizations.validate(
        principal, authorization_id
    )

    payment = checkout["payment"]
    terms = payment["payment_terms"]

    requirements = PaymentRequirements(
        scheme="exact",
        network=terms["network"],
        asset=terms["asset"],
        amount=terms["amount_units"],
        pay_to=terms["recipient"],
        max_timeout_seconds=300,
        extra={"name": "USDC", "version": "2"},
    )

    key = key_factory()
    try:
        signer = AuthorizedKmsSigner(
            key,
            checkout_service.authorizations,
            principal,
            authorization_id,
            payment["payment_id"],
            expected_buyer=expected_buyer,
        )
        client = x402ClientSync()
        register_exact_evm_client(client, signer, networks=REDE)
        payload = client.create_payment_payload(
            PaymentRequired(accepts=[requirements])
        )
    finally:
        key.fechar()

    # Se houver falha depois da assinatura, a autorização permanece
    # consumida. A recuperação deve consultar a tentativa existente.
    checkout_service.mark_claimed(principal, order_id)
    return payload
