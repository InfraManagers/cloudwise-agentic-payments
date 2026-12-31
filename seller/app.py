from fastapi import FastAPI

app = FastAPI(
    title="Cloudwise Seller",
    description=(
        "Seller de planos personalizados de adequação AWS. "
        "Dados e custos de infraestrutura são simulados."
    ),
    version="0.1.0",
)


@app.get("/health", tags=["Operação"])
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "cloudwise-seller",
    }
