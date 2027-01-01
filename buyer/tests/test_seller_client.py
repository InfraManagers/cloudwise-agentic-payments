"""Tests for the read-only Seller adapter."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from buyer.adapters.seller_client import SellerClient, SellerUnavailableError

ROOT = Path(__file__).resolve().parents[2]


def load_offer() -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(
        (ROOT / "contracts/examples/offer.json").read_text(encoding="utf-8-sig")
    )
    return payload


def test_list_offers() -> None:
    offer = load_offer()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/offers"
        return httpx.Response(200, json=[offer])

    client = SellerClient(
        "http://seller.test",
        transport=httpx.MockTransport(handler),
    )

    assert client.list_offers() == [offer]


def test_empty_catalog() -> None:
    client = SellerClient(
        "http://seller.test",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=[])),
    )

    assert client.list_offers() == []


@pytest.mark.parametrize("status", [302, 404, 500, 503])
def test_http_failure(status: int) -> None:
    client = SellerClient(
        "http://seller.test",
        transport=httpx.MockTransport(lambda request: httpx.Response(status)),
    )

    with pytest.raises(SellerUnavailableError):
        client.list_offers()


@pytest.mark.parametrize("payload", [{}, [1], [{}], None])
def test_invalid_catalog(payload: Any) -> None:
    client = SellerClient(
        "http://seller.test",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload)),
    )

    with pytest.raises(SellerUnavailableError):
        client.list_offers()


def test_invalid_json() -> None:
    client = SellerClient(
        "http://seller.test",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text="invalid")),
    )

    with pytest.raises(SellerUnavailableError):
        client.list_offers()


def test_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    client = SellerClient(
        "http://seller.test",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(SellerUnavailableError):
        client.list_offers()
