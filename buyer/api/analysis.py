"""Infrastructure analysis endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from buyer.adapters.seller_client import SellerUnavailableError
from buyer.core.config import Settings, get_settings
from buyer.models.analysis import AnalysisRequest, AnalysisResponse
from buyer.models.contracts import ContractValidationError
from buyer.services.analysis import AnalysisService

router = APIRouter(prefix="/analysis", tags=["Analysis"])


@router.post("", response_model=AnalysisResponse)
def analyze_infrastructure(
    payload: AnalysisRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AnalysisResponse:
    if settings.app_env != "development":
        raise HTTPException(
            status_code=503,
            detail="Authenticated analysis integration is pending.",
        )

    try:
        return AnalysisService(settings).analyze(payload)

    except ContractValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except SellerUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="Seller catalog unavailable.",
        ) from exc
