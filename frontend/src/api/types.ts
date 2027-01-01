/**
 * Formatos devolvidos pela API do Buyer. Seguem buyer/models e
 * contracts/transaction.schema.json. Dinheiro nunca é decimal: BRL usa centavos
 * inteiros e USDC usa unidades inteiras (6 casas) em texto.
 */
export interface Configuration {
  vcpu: number;
  memory_gib: number;
  storage_gib: number;
}

export interface Assessment {
  current_configuration: Configuration;
  current_monthly_cost_brl_cents: number;
  minimum_requirements: Configuration;
  utilization: {
    period_start: string;
    period_end: string;
    peak_vcpu_used: number;
    peak_memory_gib_used: number;
    peak_storage_gib_used: number;
  };
  constraints: string[];
}

export interface Company {
  company_id: string;
  owner_user_id: string;
  name: string;
  created_at: string;
}

export interface OfferEvaluation {
  offer_id: string;
  offer_version: number;
  target_configuration: Configuration;
  technically_compatible: boolean;
  available: boolean;
  monthly_cost_brl_cents: number;
  monthly_savings_brl_cents: number;
  annual_savings_brl_cents: number;
  reasons: string[];
}

export type DecisionAction =
  'optimize' | 'maintain' | 'no_compatible_offer' | 'insufficient_data';

export interface Decision {
  action: DecisionAction;
  required_capacity: Configuration | null;
  current_monthly_cost_brl_cents: number;
  recommended_offer_id: string | null;
  recommended_offer_version: number | null;
  monthly_savings_brl_cents: number;
  annual_savings_brl_cents: number;
  evaluations: OfferEvaluation[];
  reasons: string[];
}

export interface TaskInput {
  resource_id: string;
  assessment: Assessment;
  message?: string;
}

export interface Task {
  task_id: string;
  company_id: string;
  user_id: string;
  resource_id: string;
  request: { assessment: Assessment; message: string };
  analysis: {
    decision: Decision;
    explanation: string;
    explanation_source: 'bedrock' | 'deterministic';
  };
  created_at: string;
}

export interface PaymentTerms {
  network: string;
  asset: string;
  amount_units: string;
  recipient: string;
}

export type OrderStatus =
  | 'awaiting_authorization'
  | 'awaiting_payment'
  | 'payment_pending'
  | 'paid'
  | 'fulfilled'
  | 'expired';

export interface Order {
  order_id: string;
  task_id: string;
  resource_id: string;
  offer_snapshot: {
    offer_id: string;
    title: string;
    target_configuration: Configuration;
    payment_terms: PaymentTerms;
  };
  status: OrderStatus;
  created_at: string;
  expires_at: string;
  payment_id: string | null;
}

export interface Authorization {
  authorization_id: string;
  order_id: string;
  status: 'awaiting_approval' | 'approved' | 'rejected' | 'expired' | 'revoked';
  human_approval_required: boolean;
  approved_at: string | null;
  created_at: string;
  expires_at: string;
}

export interface Budget {
  budget_id: string;
  total_budget_units: number;
  confirmed_units: number;
  reserved_units: number;
}

export type PaymentPhase =
  'prepared' | 'claimed' | 'submitting' | 'submitted' | 'confirmed';

export interface PaymentProgress {
  payment: { payment_id: string; created_at: string; transaction_hash: string | null };
  phase: PaymentPhase;
  requires_reconciliation: boolean;
}

export interface PurchaseRun {
  task_id: string;
  order: Order;
  /** Ausente quando o pedido já tem um pagamento a recuperar. */
  authorization?: Authorization;
  budget: Budget;
  execution_status:
    'recovery_required' | 'awaiting_human_approval' | 'blocked' | 'execution_requested';
}

export interface PurchaseResult {
  order: Order;
  payment: {
    payment_id: string;
    payment_terms: PaymentTerms;
    status: 'pending' | 'confirmed' | 'failed';
    /** Nulo só na fonte simulada, que nunca move moedas. */
    transaction_hash: string | null;
    created_at: string;
    confirmed_at: string | null;
  };
  delivery: {
    delivery_id: string;
    resource_id: string;
    previous_configuration: Configuration;
    recommended_configuration: Configuration;
    current_monthly_cost_brl_cents: number;
    estimated_monthly_cost_brl_cents: number;
    estimated_monthly_savings_brl_cents: number;
    required_validations: string[];
    procedures: string[];
    rollback_guidance: string;
    generated_at: string;
  };
  receipt: {
    receipt_id: string;
    order_id: string;
    authorization_id: string;
    payment_id: string;
    payment_terms: PaymentTerms;
    transaction_hash: string | null;
    confirmed_at: string;
    issued_at: string;
  };
  /** Conferência independente na rede de teste. Nula na simulação. */
  verification: {
    block_number: number;
    confirmations: number;
  } | null;
  audit: { event: string; at: string }[];
  /** O Buyer aplica o plano comprado ao servidor analisado, em simulação. */
  plan_usage: {
    simulated_configuration: Configuration;
    required_capacity: Configuration;
    capacity_validation_passed: boolean;
    estimated_monthly_savings_brl_cents: number;
    estimated_annual_savings_brl_cents: number;
    estimated_savings_percentage: number;
    infrastructure_modified: boolean;
  };
}

/** Regras de compra. A API do Buyer não as informa. Valores em unidades de USDC. */
export interface PurchaseRules {
  automatic_limit_units: number;
  max_purchase_units: number;
  total_budget_units: number;
}
