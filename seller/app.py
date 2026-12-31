"""API do Seller de referência do CloudWise."""

from contextlib import asynccontextmanager
from copy import deepcopy
from typing import Any

from fastapi import FastAPI, HTTPException, Request

from seller.catalog import build_catalog


@asynccontextmanager
async def lifespan(application: FastAPI):
    application.state.offers = {
        offer["offer_id"]: offer
        for offer in build_catalog()
    }
    yield


app = FastAPI(
    title="CloudWise Seller",
    description=(
        "Seller de planos personalizados de adequação AWS. "
        "Configurações e custos de infraestrutura são simulados."
    ),
    version="0.2.0",
    lifespan=lifespan,
)


@app.get("/health", tags=["Operação"])
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "cloudwise-seller",
    }


@app.get("/offers", tags=["Catálogo"])
def list_offers(request: Request) -> list[dict[str, Any]]:
    return deepcopy(list(request.app.state.offers.values()))


@app.get("/offers/{offer_id}", tags=["Catálogo"])
def get_offer(offer_id: str, request: Request) -> dict[str, Any]:
    offer = request.app.state.offers.get(offer_id)

    if offer is None:
        raise HTTPException(
            status_code=404,
            detail="Oferta não encontrada.",
        )

    return deepcopy(offer)
