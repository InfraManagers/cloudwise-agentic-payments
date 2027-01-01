"""Configuração do runtime de assinatura usando sua própria role AWS."""

import os

from fastapi import HTTPException

from buyer.adapters.task_access import TaskAccessAdapter
from buyer.core.auth import authenticate_token
from buyer.core.config import get_settings
from buyer.repositories.ownership import DynamoOwnershipRepository
from buyer.repositories.tasks import DynamoTaskRepository
from buyer.services.identity import CompanyNotFoundError, IdentityService
from buyer.services.order_intent import OrderIntentService
from buyer.services.tasks import TaskService
from payments.authorization_store import DynamoAuthorizationStore
from payments.checkout import PaymentCheckoutService
from payments.signature import ChaveKMS
from payments.signing_authorization import SigningAuthorizationService
from payments.signing_runtime import SigningRuntime
from seller.checkout_repository import DynamoCheckoutRepository
from seller.financial_policy import FinancialPolicyProvider
from seller.integrated_orders import IntegratedOrderService
from seller.orders import Principal


def build_runtime():
    settings = get_settings()
    key_arn = os.environ.get("PAYMENTS_KMS_KEY_ARN", "").strip()

    if not key_arn:
        raise RuntimeError("Signing key is not configured.")

    # Este bootstrap destina-se ao runtime implantado na AWS.
    if settings.dynamodb_endpoint_url:
        raise RuntimeError("Custom DynamoDB endpoints are disabled.")

    identity_service = IdentityService(
        DynamoOwnershipRepository.from_settings(settings)
    )
    tasks = TaskService(
        DynamoTaskRepository.from_settings(settings)
    )
    task_access = TaskAccessAdapter(tasks)
    repository = DynamoCheckoutRepository.from_environment()

    orders = IntegratedOrderService(
        offers={},
        can_access_task=task_access,
        repository=repository,
        order_intents=OrderIntentService(tasks),
    )
    authorizations = SigningAuthorizationService(
        store=DynamoAuthorizationStore(
            repository._client, repository._table
        ),
        load_policy=FinancialPolicyProvider(),
        load_order=orders.get,
        can_access_task=task_access,
    )
    checkout = PaymentCheckoutService(
        orders, authorizations, repository
    )

    def resolve_principal(token):
        user = authenticate_token(token, settings)
        try:
            identity = identity_service.resolve_principal(user)
        except CompanyNotFoundError:
            raise HTTPException(404, "Company not found.") from None

        return Principal(
            company_id=identity.company_id,
            user_id=identity.user_id,
        )

    # O SDK usa as credenciais temporárias da role do próprio runtime.
    def key_factory():
        return ChaveKMS(None, key_arn)

    return SigningRuntime(
        checkout,
        resolve_principal,
        key_factory,
    )
