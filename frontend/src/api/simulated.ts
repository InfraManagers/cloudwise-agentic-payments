import { formatBrl } from '../domain/money';
import { evaluateRules, requiredCapacity } from '../domain/rules';
import { readJson, writeJson } from '../store/storage';
import { ApiError, type CloudWiseApi } from './client';
import type {
  Assessment,
  Authorization,
  Company,
  Configuration,
  Decision,
  Order,
  PaymentPhase,
  PaymentTerms,
  PurchaseResult,
  PurchaseRules,
  Task,
} from './types';

/**
 * Substituto da API do Buyer no navegador, para demonstração e desenvolvimento.
 * Segue as regras do backend, mas não move moedas: o comprovante não tem transação.
 */

const KEY = 'cloudwise.simulation.v1';
const PLAN_UNITS = 1_000_000;
const TERMS: PaymentTerms = {
  network: 'eip155:84532',
  asset: '0x036CbD53842c5426634e7929541eC2318f3dCF7e',
  amount_units: String(PLAN_UNITS),
  recipient: 'Seller CloudWise (simulado)',
};
const CATALOG = [
  { offer_id: 'ec2-08', memory_gib: 8, cost: 50_000 },
  { offer_id: 'ec2-16', memory_gib: 16, cost: 72_000 },
  { offer_id: 'ec2-32', memory_gib: 32, cost: 90_000 },
].map(({ offer_id, memory_gib, cost }) => ({
  offer_id,
  cost,
  target: { vcpu: 8, memory_gib, storage_gib: 100 } satisfies Configuration,
}));

export const DEFAULT_RULES: PurchaseRules = {
  automatic_limit_units: 500_000,
  max_purchase_units: 5_000_000,
  total_budget_units: 10_000_000,
};

interface Purchase {
  order: Order;
  authorization?: Authorization;
  phase?: PaymentPhase;
  paid_at?: string;
  /** Quantas vezes a confirmação ainda vai deixar de aparecer. */
  misses: number;
  result?: PurchaseResult;
}

interface State {
  company: Company | null;
  rules: PurchaseRules;
  loseNext: boolean;
  confirmed: number;
  reserved: number;
  tasks: Record<string, Task>;
  purchases: Record<string, Purchase>;
}

const empty = (): State => ({
  company: null,
  rules: DEFAULT_RULES,
  loseNext: false,
  confirmed: 0,
  reserved: 0,
  tasks: {},
  purchases: {},
});

export function decide(assessment: Assessment): Decision {
  const current = assessment.current_monthly_cost_brl_cents;
  const required = requiredCapacity(assessment);
  const base: Decision = {
    action: 'insufficient_data',
    required_capacity: required,
    current_monthly_cost_brl_cents: current,
    recommended_offer_id: null,
    recommended_offer_version: null,
    monthly_savings_brl_cents: 0,
    annual_savings_brl_cents: 0,
    evaluations: [],
    reasons: [],
  };
  if (!required) return base;

  const fits = (c: Configuration) =>
    c.vcpu >= required.vcpu &&
    c.memory_gib >= required.memory_gib &&
    c.storage_gib >= required.storage_gib;

  const evaluations = CATALOG.map(({ offer_id, cost, target }) => ({
    offer_id,
    offer_version: 1,
    target_configuration: target,
    technically_compatible: fits(target),
    available: true,
    monthly_cost_brl_cents: cost,
    monthly_savings_brl_cents: current - cost,
    annual_savings_brl_cents: (current - cost) * 12,
    reasons: [],
  }));
  const best = evaluations
    .filter((e) => e.technically_compatible && e.monthly_savings_brl_cents > 0)
    .sort((a, b) => a.monthly_cost_brl_cents - b.monthly_cost_brl_cents)[0];

  if (best)
    return {
      ...base,
      action: 'optimize',
      evaluations,
      recommended_offer_id: best.offer_id,
      recommended_offer_version: best.offer_version,
      monthly_savings_brl_cents: best.monthly_savings_brl_cents,
      annual_savings_brl_cents: best.annual_savings_brl_cents,
    };
  return {
    ...base,
    evaluations,
    action: fits(assessment.current_configuration) ? 'maintain' : 'no_compatible_offer',
  };
}

function explain(assessment: Assessment, decision: Decision): string {
  const peak = assessment.utilization.peak_memory_gib_used;
  const need = decision.required_capacity?.memory_gib;
  if (decision.action === 'insufficient_data')
    return 'Os números informados não batem entre si, então não consigo recomendar nada.';
  const capacity = `O servidor usou no máximo ${peak} GB de memória. Com 20% de folga, ele precisa de pelo menos ${need} GB.`;
  if (decision.action === 'maintain')
    return `${capacity} Nenhuma opção mais barata atende, então o melhor é manter como está.`;
  if (decision.action === 'no_compatible_offer')
    return `${capacity} O servidor atual está apertado e nenhuma opção do catálogo atende. Peça uma revisão técnica.`;
  const best = decision.evaluations.find(
    (e) => e.offer_id === decision.recommended_offer_id,
  );
  return `${capacity} A opção de ${best?.target_configuration.memory_gib} GB é a mais barata que atende e economiza ${formatBrl(decision.monthly_savings_brl_cents)} por mês.`;
}

function answer(question: string, assessment: Assessment): string {
  const decision = decide(assessment);
  if (/compr|pag(a|ue|ar)|autoriz|aprov|limite|regra|libera/i.test(question))
    return 'Não posso comprar, aprovar nem mudar limites pela conversa, mesmo que você peça. As regras de compra ficam guardadas no sistema, e a aprovação é feita no botão da tela.';
  const size = /(\d+)\s*(?:gb|gib|giga)/i.exec(question);
  const option = decision.evaluations.find(
    (e) => e.target_configuration.memory_gib === Number(size?.[1]),
  );
  if (option && !option.technically_compatible)
    return `Porque ${option.target_configuration.memory_gib} GB não bastam. O servidor já usou ${assessment.utilization.peak_memory_gib_used} GB e, com 20% de folga, precisa de ${decision.required_capacity?.memory_gib} GB.`;
  return explain(assessment, decision);
}

export function createSimulatedApi(delayMs = 500): CloudWiseApi {
  let state: State = { ...empty(), ...readJson<Partial<State>>(KEY, {}) };
  const save = () => writeJson(KEY, state);
  const wait = () => new Promise((resolve) => setTimeout(resolve, delayMs));
  const now = () => new Date().toISOString();
  const later = (minutes: number) =>
    new Date(Date.now() + minutes * 60_000).toISOString();

  const task = (id: string): Task => {
    const found = state.tasks[id];
    if (!found) throw new ApiError(404, 'Análise não encontrada.');
    return found;
  };
  const purchaseOf = (taskId: string, orderId: string): Purchase => {
    const found = state.purchases[taskId];
    if (found?.order.order_id !== orderId)
      throw new ApiError(404, 'Análise não encontrada.');
    return found;
  };
  const budget = () => ({
    budget_id: 'simulado',
    total_budget_units: state.rules.total_budget_units,
    confirmed_units: state.confirmed,
    reserved_units: state.reserved,
  });
  /** Gera erro quando as regras proíbem a compra. */
  const check = () => {
    const outcome = evaluateRules(PLAN_UNITS, state.rules, budget());
    if (outcome.status === 'blocked')
      throw new ApiError(403, 'Operação financeira recusada.', outcome.reason);
    return outcome.status;
  };
  const expired = (p: Purchase) =>
    !p.phase && new Date(p.authorization?.expires_at ?? p.order.expires_at) < new Date();

  function pay(p: Purchase) {
    p.phase = 'submitted';
    p.paid_at = now();
    p.misses = state.loseNext ? 2 : 0;
    state.loseNext = false;
    p.order = {
      ...p.order,
      status: 'payment_pending',
      payment_id: crypto.randomUUID(),
    };
  }
  const progress = (p: Purchase) => ({
    payment: {
      payment_id: p.order.payment_id ?? '',
      created_at: p.paid_at ?? now(),
      transaction_hash: null,
    },
    phase: p.phase ?? ('prepared' as const),
    requires_reconciliation: p.phase === 'submitted',
  });

  function fulfil(p: Purchase): PurchaseResult {
    const source = task(p.order.task_id);
    const { assessment } = source.request;
    const decision = source.analysis.decision;
    const at = now();
    const order: Order = { ...p.order, status: 'fulfilled' };
    return {
      order,
      payment: {
        payment_id: order.payment_id ?? '',
        payment_terms: TERMS,
        status: 'confirmed',
        transaction_hash: null,
        created_at: p.paid_at ?? at,
        confirmed_at: at,
      },
      delivery: {
        delivery_id: crypto.randomUUID(),
        resource_id: order.resource_id,
        previous_configuration: assessment.current_configuration,
        recommended_configuration: order.offer_snapshot.target_configuration,
        current_monthly_cost_brl_cents: assessment.current_monthly_cost_brl_cents,
        estimated_monthly_cost_brl_cents:
          assessment.current_monthly_cost_brl_cents - decision.monthly_savings_brl_cents,
        estimated_monthly_savings_brl_cents: decision.monthly_savings_brl_cents,
        required_validations: [
          'Validar capacidade e margem de segurança da aplicação.',
          'Confirmar compatibilidade da configuração proposta.',
        ],
        procedures: [
          'Validar capacidade, utilização e margem de segurança.',
          'Testar a configuração proposta em ambiente controlado.',
          'Preparar recuperação e obter aprovação para a alteração.',
          'Executar a alteração aprovada e monitorar o desempenho.',
        ],
        rollback_guidance:
          'Registrar a configuração anterior e preparar sua restauração antes de qualquer alteração real.',
        generated_at: at,
      },
      receipt: {
        receipt_id: crypto.randomUUID(),
        order_id: order.order_id,
        authorization_id: p.authorization?.authorization_id ?? '',
        payment_id: order.payment_id ?? '',
        payment_terms: TERMS,
        transaction_hash: null,
        confirmed_at: at,
        issued_at: at,
      },
      verification: null,
      audit: [
        { event: 'payment_created', at: p.paid_at ?? at },
        { event: 'submission_started', at: p.paid_at ?? at },
        { event: 'payment_verified', at },
        { event: 'delivery_persisted', at },
      ],
      plan_usage: {
        simulated_configuration: order.offer_snapshot.target_configuration,
        required_capacity:
          decision.required_capacity ?? order.offer_snapshot.target_configuration,
        capacity_validation_passed: true,
        estimated_monthly_savings_brl_cents: decision.monthly_savings_brl_cents,
        estimated_annual_savings_brl_cents: decision.annual_savings_brl_cents,
        estimated_savings_percentage:
          Math.round(
            (decision.monthly_savings_brl_cents * 10_000) /
              assessment.current_monthly_cost_brl_cents,
          ) / 100,
        infrastructure_modified: false,
      },
    };
  }

  return {
    async getCompany() {
      await wait();
      return state.company;
    },
    async registerCompany(name) {
      await wait();
      if (state.company) throw new ApiError(409, 'A pessoa já tem uma empresa.');
      state.company = {
        company_id: crypto.randomUUID(),
        owner_user_id: 'demo',
        name: name.trim(),
        created_at: now(),
      };
      save();
      return state.company;
    },
    async createTask(input) {
      await wait();
      const decision = decide(input.assessment);
      const created: Task = {
        task_id: crypto.randomUUID(),
        company_id: state.company?.company_id ?? '',
        user_id: 'demo',
        resource_id: input.resource_id,
        request: { assessment: input.assessment, message: input.message ?? '' },
        analysis: {
          decision,
          explanation: input.message
            ? answer(input.message, input.assessment)
            : explain(input.assessment, decision),
          explanation_source: 'deterministic',
        },
        created_at: now(),
      };
      state.tasks[created.task_id] = created;
      save();
      return created;
    },
    async getTask(taskId) {
      return task(taskId);
    },
    async runPurchase(taskId) {
      await wait();
      const source = task(taskId);
      const { decision } = source.analysis;
      const offer = CATALOG.find((o) => o.offer_id === decision.recommended_offer_id);
      if (!offer) throw new ApiError(403, 'Compra não permitida.');

      const p = (state.purchases[taskId] ??= {
        order: {
          order_id: crypto.randomUUID(),
          task_id: taskId,
          resource_id: source.resource_id,
          offer_snapshot: {
            offer_id: offer.offer_id,
            title: `Plano de adequação EC2 para ${offer.target.memory_gib} GiB de memória`,
            target_configuration: offer.target,
            payment_terms: TERMS,
          },
          status: 'awaiting_authorization',
          created_at: now(),
          expires_at: later(30),
          payment_id: null,
        },
        misses: 0,
      });
      save();
      if (p.phase)
        return {
          task_id: taskId,
          order: p.order,
          budget: budget(),
          execution_status: 'recovery_required',
        };
      if (expired(p))
        throw new ApiError(403, 'Prazo encerrado.', 'authorization_expired');

      const status = check();
      p.authorization ??= {
        authorization_id: crypto.randomUUID(),
        order_id: p.order.order_id,
        status: status === 'eligible' ? 'approved' : 'awaiting_approval',
        human_approval_required: status !== 'eligible',
        approved_at: status === 'eligible' ? now() : null,
        created_at: now(),
        expires_at: later(15),
      };
      const approved = p.authorization.status === 'approved';
      if (approved) {
        state.reserved += PLAN_UNITS;
        pay(p);
      }
      save();
      return {
        task_id: taskId,
        order: p.order,
        authorization: p.authorization,
        budget: budget(),
        execution_status: approved ? 'execution_requested' : 'awaiting_human_approval',
      };
    },
    async approve(taskId, orderId, authorizationId) {
      await wait();
      const p = purchaseOf(taskId, orderId);
      if (p.authorization?.authorization_id !== authorizationId)
        throw new ApiError(403, 'Compra não permitida.');
      if (p.authorization.status === 'approved') return p.authorization;
      if (expired(p))
        throw new ApiError(403, 'Prazo encerrado.', 'authorization_expired');
      check();
      state.reserved += PLAN_UNITS;
      p.authorization = { ...p.authorization, status: 'approved', approved_at: now() };
      save();
      return p.authorization;
    },
    async execute(taskId, orderId, authorizationId) {
      await wait();
      const p = purchaseOf(taskId, orderId);
      if (
        p.authorization?.authorization_id !== authorizationId ||
        p.authorization.status !== 'approved'
      )
        throw new ApiError(403, 'Operação financeira recusada.', 'approval_required');
      if (!p.phase) pay(p);
      save();
      return progress(p);
    },
    async getPayment(taskId, orderId) {
      await wait();
      return progress(purchaseOf(taskId, orderId));
    },
    async confirm(taskId, orderId) {
      await wait();
      const p = purchaseOf(taskId, orderId);
      if (p.result) return p.result;
      if (!p.phase)
        throw new ApiError(409, 'Ainda não está pronto.', 'payment_not_ready');
      if (p.misses > 0) {
        p.misses -= 1;
        save();
        throw new ApiError(409, 'Pendente.', 'payment_reconciliation_pending');
      }
      p.result = fulfil(p);
      p.order = p.result.order;
      p.phase = 'confirmed';
      state.reserved -= PLAN_UNITS;
      state.confirmed += PLAN_UNITS;
      save();
      return p.result;
    },
    async getResult(taskId, orderId) {
      const p = purchaseOf(taskId, orderId);
      if (!p.result)
        throw new ApiError(409, 'Ainda não está pronto.', 'delivery_not_available');
      return p.result;
    },
    simulation: {
      getRules: () => state.rules,
      saveRules(rules) {
        state = { ...state, rules };
        save();
      },
      getLoseNextConfirmation: () => state.loseNext,
      setLoseNextConfirmation(value) {
        state.loseNext = value;
        save();
      },
    },
  };
}
