"""Bridge authenticated Buyer identities to Seller principals."""

from typing import Annotated

from fastapi import Depends

from buyer.api.company import require_principal as require_buyer_principal
from buyer.models.identity import Principal as BuyerPrincipal
from seller.orders import Principal


def require_integrated_principal(
    principal: Annotated[
        BuyerPrincipal, Depends(require_buyer_principal)
    ],
) -> Principal:
    return Principal(
        company_id=principal.company_id,
        user_id=principal.user_id,
    )
