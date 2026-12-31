import unittest

from x402.schemas import PaymentRequirements

from payments.budget import Orcamento
from payments.signature import BUYER, REDE, SELLER, USDC, validar_oferta


def offer():
    return PaymentRequirements(
        scheme="exact",
        network=REDE,
        asset=USDC,
        amount="1000000",
        pay_to=SELLER,
        max_timeout_seconds=300,
        extra={"name": "USDC", "version": "2"},
    )


class PaymentPolicyTest(unittest.TestCase):
    def test_expected_offer_is_accepted(self):
        validar_oferta(offer())

    def test_changed_financial_conditions_are_rejected(self):
        cases = [
            {"network": "eip155:8453"},
            {"asset": "0x" + "1" * 40},
            {"pay_to": BUYER},
            {"amount": "2000000"},
            {"max_timeout_seconds": 7200},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                changed = offer().model_copy(update=changes)
                with self.assertRaises(ValueError):
                    validar_oferta(changed)

    def test_budget_cannot_be_exceeded(self):
        budget = Orcamento(1_000_000)
        budget.reservar(1_000_000)
        with self.assertRaises(ValueError):
            budget.reservar(1)


if __name__ == "__main__":
    unittest.main()
