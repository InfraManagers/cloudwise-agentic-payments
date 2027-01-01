from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from buyer.api.analysis import router as analysis_router
from buyer.api.company import router as company_router
from buyer.api.health import router as health_router
from buyer.api.purchases import router as purchases_router
from buyer.api.tasks import router as tasks_router
from buyer.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else get_settings()
    development = config.app_env == "development"

    application = FastAPI(
        title="CloudWise Buyer API",
        version="0.1.0",
        description="Intelligent cloud procurement and FinOps optimization.",
        docs_url="/docs" if development else None,
        redoc_url="/redoc" if development else None,
        openapi_url="/openapi.json" if development else None,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[str(config.frontend_url).rstrip("/")],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

    application.dependency_overrides[get_settings] = lambda: config
    application.include_router(health_router)
    application.include_router(analysis_router)
    application.include_router(company_router)
    application.include_router(tasks_router)
    application.include_router(purchases_router)

    return application


app = create_app()
