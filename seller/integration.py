"""Initialize shared Buyer and Seller integration services."""

import os

from web3 import Web3

from buyer.adapters.task_access import TaskAccessAdapter
from buyer.core.config import get_settings
from buyer.repositories.tasks import DynamoTaskRepository
from buyer.services.order_intent import OrderIntentService
from buyer.services.tasks import TaskService
from payments.authorization_store import DynamoAuthorizationStore
from payments.checkout import PaymentCheckoutService
from seller.payment_recovery import RecoverableFulfillmentService
from payments.signature import ChaveKMS
from payments.signing_authorization import SigningAuthorizationService
from payments.verification import EvmPaymentVerifier
from payments.x402_gateway import X402Gateway
from seller.checkout_repository import DynamoCheckoutRepository
from seller.financial_policy import FinancialPolicyProvider
from seller.integrated_orders import IntegratedOrderService
from seller.payment_execution import PaymentExecutionService


def initialize_order_services(application, offers):
    settings = get_settings()

    tasks = TaskService(
        DynamoTaskRepository.from_settings(settings)
    )

    task_access = TaskAccessAdapter(tasks)
    repository = DynamoCheckoutRepository.from_environment()

    order_service = IntegratedOrderService(
        offers=offers,
        can_access_task=task_access,
        repository=repository,
        order_intents=OrderIntentService(tasks),
    )

    authorization_store = DynamoAuthorizationStore(
        repository._client,
        repository._table,
    )

    authorization_service = SigningAuthorizationService(
        store=authorization_store,
        load_policy=FinancialPolicyProvider(),
        load_order=order_service.get,
        can_access_task=task_access,
    )

    checkout_service = PaymentCheckoutService(
        order_service=order_service,
        authorization_service=authorization_service,
        repository=repository,
    )

    gateway = X402Gateway()

    key_arn = os.environ.get("PAYMENTS_KMS_KEY_ARN", "").strip()

    def key_factory():
        return ChaveKMS(None, key_arn)

    execution_service = PaymentExecutionService(
        checkout=checkout_service,
        gateway=gateway,
        key_factory=key_factory if key_arn else None,
    )

    rpc_url = os.environ.get(
        "BASE_SEPOLIA_RPC_URL",
        "https://base-sepolia-rpc.publicnode.com",
    )

    verifier = EvmPaymentVerifier(
        Web3(
            Web3.HTTPProvider(
                rpc_url,
                request_kwargs={"timeout": 30},
            )
        ),
        minimum_confirmations=12,
    )

    fulfillment_service = RecoverableFulfillmentService(
        checkout_service,
        verifier,
    )

    application.state.task_service = tasks
    application.state.task_access = task_access
    application.state.order_repository = repository
    application.state.order_service = order_service
    application.state.authorization_service = authorization_service
    application.state.payment_checkout_service = checkout_service
    application.state.x402_gateway = gateway
    application.state.payment_execution_service = execution_service
    application.state.fulfillment_service = fulfillment_service
