"""API do Seller de referência do CloudWise."""

from contextlib import asynccontextmanager
from copy import deepcopy
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from seller.access import require_principal
from seller.authorization_api import router as authorization_router
from seller.catalog import build_catalog
from seller.checkout_api import router as checkout_router
from seller.recovery_api import router as recovery_router
from seller.payment_execution_api import router as execution_router
from seller.orders import OrderError, OrderService, Principal
from seller.repository import RepositoryUnavailable
from seller.integrated_access import require_integrated_principal
from seller.integration import initialize_order_services


@asynccontextmanager
async def lifespan(application: FastAPI):
    offers = {
        offer["offer_id"]: offer
        for offer in build_catalog()
    }
    application.state.offers = offers

    initialize_order_services(application, offers)
    try:
        yield
    finally:
        signing_client = getattr(
            application.state, "signing_client", None
        )
        if signing_client is not None:
            signing_client.close()


app = FastAPI(
    title="CloudWise Seller",
    description=(
        "Seller de planos personalizados de adequação AWS. "
        "Configurações e custos de infraestrutura são simulados."
    ),
    version="0.3.0",
    lifespan=lifespan,
)


def get_order_service(request: Request) -> OrderService:
    return request.app.state.order_service


@app.exception_handler(RepositoryUnavailable)
async def handle_repository_error(
    request: Request,
    error: RepositoryUnavailable,
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": (
                "Armazenamento indisponível. Para criar pedidos, "
                "reutilize a mesma Idempotency-Key ao tentar novamente."
            )
        },
    )


@app.exception_handler(OrderError)
async def handle_order_error(
    request: Request,
    error: OrderError,
) -> JSONResponse:
    return JSONResponse(
        status_code=error.status_code,
        content={"detail": str(error)},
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


@app.post(
    "/orders",
    tags=["Pedidos"],
    status_code=201,
    responses={
        200: {"description": "Pedido existente recuperado por idempotência"},
        404: {"description": "Oferta ou tarefa não acessível"},
        409: {"description": "Conflito de condições ou idempotência"},
        422: {"description": "Dados inválidos"},
        503: {"description": "Integração de autenticação indisponível"},
    },
)
def create_order(
    payload: dict[str, Any],
    response: Response,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[OrderService, Depends(get_order_service)],
    idempotency_key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9._:-]+$",
        ),
    ],
) -> dict[str, Any]:
    order, created = service.create(
        principal=principal,
        payload=payload,
        idempotency_key=idempotency_key,
    )
    response.status_code = 201 if created else 200
    return order


@app.get("/orders/{order_id}", tags=["Pedidos"])
def get_order(
    order_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[OrderService, Depends(get_order_service)],
) -> dict[str, Any]:
    return service.get(principal, order_id)


app.dependency_overrides[require_principal] = require_integrated_principal

app.include_router(authorization_router)
app.include_router(checkout_router)

app.include_router(recovery_router)
app.include_router(execution_router)
