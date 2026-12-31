"""Integração com o facilitador x402, sem acesso à assinatura KMS."""

from x402.http import FacilitatorConfig, HTTPFacilitatorClient


class X402Gateway:
    def __init__(self, facilitator=None):
        self.facilitator = facilitator or HTTPFacilitatorClient(
            FacilitatorConfig(url="https://facilitator.payai.network")
        )

    async def verify(self, payload, requirements):
        result = await self.facilitator.verify(payload, requirements)
        return result.is_valid is True

    async def settle(self, payload, requirements):
        return await self.facilitator.settle(payload, requirements)
