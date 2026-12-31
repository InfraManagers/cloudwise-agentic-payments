"""Confirmação do pagamento e entrega única do plano."""

from copy import deepcopy
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

from payments.authorization import order_binding
from payments.checkout import CheckoutError
from payments.fulfillment_store import FulfillmentStore
from payments.policy import order_validator, require_units
from payments.verification import payment_binding
from seller.orders import SCHEMA_ID


def validate_document(name, document):
    validator = order_validator().evolve(
        schema={"$ref": SCHEMA_ID + "#/$defs/" + name}
    )
    validator.validate(document)


def build_delivery(order, delivery_id, timestamp):
    assessment = order["assessment"]
    offer = order["offer_snapshot"]
    current = assessment["current_monthly_cost_brl_cents"]
    estimated = offer["estimated_monthly_cost_brl_cents"]

    return {
        "delivery_id": delivery_id,
        "company_id": order["company_id"],
        "order_id": order["order_id"],
        "resource_id": order["resource_id"],
        "previous_configuration": deepcopy(
            assessment["current_configuration"]
        ),
        "recommended_configuration": deepcopy(
            offer["target_configuration"]
        ),
        "current_monthly_cost_brl_cents": current,
        "estimated_monthly_cost_brl_cents": estimated,
        "estimated_monthly_savings_brl_cents": current - estimated,
        "assumptions": [
            "Custos e utilização fictícios para demonstração.",
            "Economia estimada; depende da validação da configuração.",
        ],
        "restrictions": deepcopy(assessment["constraints"]),
        "required_validations": deepcopy(offer["requirements"]),
        "procedures": [
            "Validar capacidade, utilização e margem de segurança.",
            "Testar a configuração proposta em ambiente controlado.",
            "Preparar recuperação e obter aprovação para a alteração.",
            "Executar a alteração aprovada e monitorar o desempenho.",
        ],
        "rollback_guidance": (
            "Registrar a configuração anterior e preparar sua "
            "restauração antes de qualquer alteração real."
        ),
        "generated_at": timestamp,
    }


class FulfillmentService:
    def __init__(self, checkout_service, verifier, *, clock=None):
        self.checkout = checkout_service
        self.verifier = verifier
        self.clock = clock or (lambda: datetime.now(UTC))
        self.store = FulfillmentStore(
            checkout_service.repository,
            checkout_service.authorizations.store,
        )

    def get_result(self, principal, order_id):
        checkout = self.checkout.get(principal, order_id)
        if checkout["phase"] != "confirmed":
            raise CheckoutError(409, "delivery_not_available")

        order = self.checkout._order(principal, order_id)
        return deepcopy({
            "order": order,
            "payment": checkout["payment"],
            "delivery": checkout["delivery"],
            "receipt": checkout["receipt"],
            "verification": checkout["verification"],
            "audit": checkout["audit"],
        })

    def confirm(self, principal, order_id):
        for _ in range(8):
            order = self.checkout._order(principal, order_id)
            checkout = self.checkout.get(principal, order_id)

            if checkout["phase"] == "confirmed":
                return self.get_result(principal, order_id)

            if (
                checkout["phase"] != "submitted"
                or order["status"] != "payment_pending"
                or order["payment_id"]
                != checkout["payment"]["payment_id"]
            ):
                raise CheckoutError(409, "payment_not_ready")

            payment = checkout["payment"]
            revision, state = (
                self.checkout.authorizations.store.load(
                    principal.company_id
                )
            )
            if (
                state is None
                or state["owner_user_id"] != principal.user_id
            ):
                raise CheckoutError(404, "authorization_not_found")

            # A confirmação de outra chamada pode ter ocorrido
            # entre a leitura do checkout e a leitura do orçamento.
            # Recomeça com o estado persistido mais recente.
            fresh_checkout = self.checkout.get(principal, order_id)
            if fresh_checkout != checkout:
                continue

            entry = state["authorizations"].get(
                payment["authorization_id"]
            )
            if entry is None:
                raise CheckoutError(404, "authorization_not_found")
            authorization = entry["authorization"]

            if (
                entry["reservation_state"] != "claimed"
                or authorization["status"] != "approved"
                or authorization["company_id"] != principal.company_id
                or authorization["user_id"] != principal.user_id
                or authorization["order_id"] != order_id
                or authorization["payment_terms"]
                != payment["payment_terms"]
                or payment["payment_terms"]
                != order["offer_snapshot"]["payment_terms"]
                or entry["payment_id"] != payment["payment_id"]
                or entry["order_binding"] != order_binding(order)
                or entry["transfer_authorization"]
                != checkout["transfer_authorization"]
                or state.get("payment_index", {}).get(
                    payment["payment_id"]
                ) != payment["authorization_id"]
            ):
                raise CheckoutError(409, "authorization_binding_mismatch")

            if (
                authorization["human_approval_required"]
                and authorization["approved_by"] != principal.user_id
            ):
                raise CheckoutError(409, "human_approval_missing")

            amount = int(payment["payment_terms"]["amount_units"])
            for field in (
                "reserved_units", "confirmed_units", "total_budget_units"
            ):
                require_units(state[field])
            if (
                amount != entry["amount_units"]
                or state["reserved_units"] < amount
                or state["confirmed_units"] + state["reserved_units"]
                > state["total_budget_units"]
            ):
                raise CheckoutError(409, "invalid_budget_state")

            evidence = self.verifier.verify(deepcopy(checkout))
            if evidence["payment_binding"] != payment_binding(checkout):
                raise CheckoutError(409, "verification_binding_mismatch")

            timestamp = self.clock().isoformat()
            identifier = (
                principal.company_id + ":" + order_id
                + ":" + payment["payment_id"]
            )
            delivery_id = str(uuid5(
                NAMESPACE_URL, "cloudwise:delivery:" + identifier
            ))
            receipt_id = str(uuid5(
                NAMESPACE_URL, "cloudwise:receipt:" + identifier
            ))
            delivery = build_delivery(order, delivery_id, timestamp)
            receipt = {
                "receipt_id": receipt_id,
                "company_id": principal.company_id,
                "task_id": order["task_id"],
                "order_id": order_id,
                "offer_id": order["offer_snapshot"]["offer_id"],
                "offer_version": order["offer_snapshot"]["version"],
                "authorization_id": payment["authorization_id"],
                "payment_id": payment["payment_id"],
                "payment_terms": deepcopy(payment["payment_terms"]),
                "transaction_hash": payment["transaction_hash"],
                "confirmed_at": timestamp,
                "delivery_id": delivery_id,
                "issued_at": timestamp,
            }

            completed = deepcopy(checkout)
            completed["phase"] = "confirmed"
            completed["payment"]["status"] = "confirmed"
            completed["payment"]["confirmed_at"] = timestamp
            completed["delivery"] = delivery
            completed["receipt"] = receipt
            completed["verification"] = evidence
            completed["audit"] = [
                {
                    "event": "payment_created",
                    "at": payment["created_at"],
                },
                {
                    "event": "signature_claimed",
                    "at": entry["claimed_at"],
                },
                {
                    "event": "submission_started",
                    "at": checkout["submission_started_at"],
                },
                {"event": "payment_verified", "at": timestamp},
                {"event": "delivery_persisted", "at": timestamp},
            ]

            completed_order = {
                **order,
                "status": "fulfilled",
                "delivery_id": delivery_id,
            }
            state["reserved_units"] -= amount
            state["confirmed_units"] += amount
            entry["reservation_state"] = "settled"
            entry["transaction_hash"] = payment["transaction_hash"]
            entry["settled_at"] = timestamp

            for name, document in (
                ("Order", completed_order),
                ("Payment", completed["payment"]),
                ("Delivery", delivery),
                ("Receipt", receipt),
            ):
                validate_document(name, document)

            if self.store.commit(
                order, completed_order, checkout, completed,
                revision, state,
            ):
                return self.get_result(principal, order_id)

        raise CheckoutError(
            409, "concurrent_confirmation_or_payment_already_used"
        )
