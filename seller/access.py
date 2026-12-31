"""Ponto de integração com a autenticação do backend."""

from fastapi import HTTPException

from seller.orders import Principal


def require_principal() -> Principal:
    raise HTTPException(
        status_code=503,
        detail="Autenticação de pedidos ainda não integrada.",
    )
