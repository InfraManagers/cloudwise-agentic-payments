"""CloudWise AgentCore HTTP runtime."""

from fastapi import FastAPI, HTTPException

from buyer.adapters.seller_client import SellerUnavailableError
from buyer.core.config import get_settings
from buyer.models.analysis import AnalysisRequest, AnalysisResponse
from buyer.models.contracts import ContractValidationError
from buyer.services.analysis import AnalysisService

app = FastAPI(
    title="CloudWise AgentCore Runtime",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.get("/ping")
def ping() -> dict[str, str]:
    return {"status": "Healthy"}


@app.post("/invocations", response_model=AnalysisResponse)
def invoke(payload: AnalysisRequest) -> AnalysisResponse:
    try:
        return AnalysisService(get_settings()).analyze(payload)

    except ContractValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail="Invalid infrastructure assessment.",
        ) from exc

    except SellerUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="Seller catalog unavailable.",
        ) from exc
