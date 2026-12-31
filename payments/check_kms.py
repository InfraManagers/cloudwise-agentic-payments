"""Verifica o perfil e a chave do Buyer sem assinar pagamentos."""

import boto3

from payments.signature import BUYER
from payments.wallet import address_from_public_key

KEY_ARN = (
    "arn:aws:kms:us-east-1:631570928305:"
    "key/50d82dd0-f140-42e5-908b-8c65afa51882"
)
ROLE_NAME = "cloudwise-payments-dev-PaymentRole-2J0r0PKv5UKl"


def main():
    session = boto3.Session(region_name="us-east-1")

    sts = session.client("sts")
    try:
        identity = sts.get_caller_identity()
    finally:
        sts.close()

    if f":assumed-role/{ROLE_NAME}/" not in identity["Arn"]:
        raise SystemExit("Perfil não está usando a role de pagamentos.")

    kms = session.client("kms")
    try:
        response = kms.get_public_key(KeyId=KEY_ARN)
    finally:
        kms.close()

    if response["KeySpec"] != "ECC_SECG_P256K1":
        raise SystemExit("Tipo de chave incorreto.")

    if response["KeyUsage"] != "SIGN_VERIFY":
        raise SystemExit("Uso da chave incorreto.")

    address = address_from_public_key(response["PublicKey"])
    if address.lower() != BUYER.lower():
        raise SystemExit("A chave não corresponde à carteira do Buyer.")

    print("OK: role de pagamentos assumida.")
    print("OK: acesso à chave pública do Buyer.")
    print("OK: endereço da chave corresponde à carteira abastecida.")
    print("Nenhum pagamento ou assinatura foi executado.")


if __name__ == "__main__":
    main()
