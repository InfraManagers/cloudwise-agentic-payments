"""Adaptador de assinatura exclusivo do fluxo autorizado de Payments."""

from dataclasses import dataclass

from payments.budget import Orcamento
from payments.signature import (
    BUYER,
    REDE,
    SELLER,
    USDC,
    AssinadorKMS,
)


@dataclass(frozen=True)
class AuthorizedPrice:
    preco_unidades: int


class AuthorizedKmsSigner:
    """Deve ser construído pelo backend Payments, com identidade validada."""

    def __init__(
        self,
        key,
        authorization_service,
        principal,
        authorization_id,
        payment_id,
        *,
        expected_buyer=BUYER,
    ):
        authorization = authorization_service.validate(
            principal, authorization_id
        )
        terms = authorization["payment_terms"]

        # O MVP mantém uma rede, um ativo e um Seller configurados.
        if (
            terms["network"] != REDE
            or terms["asset"].lower() != USDC.lower()
            or terms["recipient"].lower() != SELLER.lower()
        ):
            raise ValueError("Condições incompatíveis com o assinador do MVP.")

        self._authorization_service = authorization_service
        self._principal = principal
        self._authorization_id = authorization_id
        self._payment_id = payment_id

        amount = int(terms["amount_units"])
        self._signer = AssinadorKMS(
            key,
            Orcamento(amount),
            endereco_esperado=expected_buyer,
            servico=AuthorizedPrice(amount),
            before_sign=self._claim,
        )

    @property
    def address(self):
        return self._signer.address

    def _claim(self, transfer):
        self._authorization_service.claim_for_signing(
            self._principal,
            self._authorization_id,
            self._payment_id,
            transfer,
            expected_payer=self.address,
        )

    def sign_typed_data(self, domain, types, primary_type, message):
        return self._signer.sign_typed_data(
            domain, types, primary_type, message
        )
