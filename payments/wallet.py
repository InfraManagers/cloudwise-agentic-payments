"""Conversão de chave pública KMS para endereço Ethereum."""

import base64
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from eth_utils import keccak, to_checksum_address


def address_from_public_key(public_der: bytes) -> str:
    key = serialization.load_der_public_key(public_der)

    if not isinstance(key, ec.EllipticCurvePublicKey):
        raise ValueError("A chave precisa ser de curva elíptica.")

    if not isinstance(key.curve, ec.SECP256K1):
        raise ValueError("A curva precisa ser secp256k1.")

    public = key.public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    return to_checksum_address(keccak(public[1:])[-20:])


def main() -> None:
    encoded = sys.stdin.read().strip()
    if not encoded:
        raise SystemExit("Nenhuma chave pública recebida.")

    public_der = base64.b64decode(encoded, validate=True)
    print("Endereço da carteira:", address_from_public_key(public_der))


if __name__ == "__main__":
    main()
