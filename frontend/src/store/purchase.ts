import { ApiError, type CloudWiseApi } from '../api/client';
import type { Budget, PurchaseResult } from '../api/types';
import type { AnalysisRecord } from './records';

/** Um pedido dura 30 minutos no backend; depois é preciso uma nova análise. */
const ORDER_LIFE_MS = 30 * 60_000;

export interface PurchaseUpdate {
  record: AnalysisRecord;
  budget?: Budget;
  result?: PurchaseResult;
  /** Mensagem para a pessoa. O registro continua com a etapa verdadeira. */
  notice?: string;
  /** O pagamento autorizado não chegou a sair, então é seguro enviar. */
  notSent?: boolean;
}

const NO_ANSWER =
  'O serviço de compra não respondeu. Você pode pedir de novo: o pedido é o mesmo e não gera outra cobrança. Se a empresa é nova, as regras de compra dela podem ainda não ter sido configuradas.';

const past = (iso: string | undefined, extra = 0) =>
  iso !== undefined && new Date(iso).getTime() + extra < Date.now();

function refused(record: AnalysisRecord, error: unknown): PurchaseUpdate {
  if (!(error instanceof ApiError)) throw error;
  if (error.status === 403) {
    const expired =
      error.reason === 'authorization_expired' ||
      past(record.authorization_expires_at) ||
      past(record.requested_at, ORDER_LIFE_MS);
    if (expired) return { record: { ...record, stage: 'expired' } };
    return {
      record: { ...record, stage: 'blocked' },
    };
  }
  if (error.outcomeUnknown) return { record, notice: NO_ANSWER };
  return {
    record,
    notice:
      'O pedido não pôde continuar porque algo mudou desde a análise. Analise o servidor de novo.',
  };
}

/** Pede ao agente para comprar o plano recomendado, dentro das regras da empresa. */
export async function requestPurchase(
  api: CloudWiseApi,
  current: AnalysisRecord,
): Promise<PurchaseUpdate> {
  const record: AnalysisRecord = {
    ...current,
    requested_at: current.requested_at ?? new Date().toISOString(),
  };
  try {
    const run = await api.runPurchase(record.task_id);
    const auth = run.authorization;
    const next: AnalysisRecord = {
      ...record,
      order_id: run.order.order_id,
      plan_units: run.order.offer_snapshot.payment_terms.amount_units,
      ...(auth
        ? {
            authorization_id: auth.authorization_id,
            authorization_expires_at: auth.expires_at,
            human_approval: auth.human_approval_required,
            ...(auth.approved_at ? { approved_at: auth.approved_at } : {}),
          }
        : {}),
    };
    const { budget } = run;
    if (run.execution_status === 'awaiting_human_approval')
      return { record: { ...next, stage: 'approval' }, budget };
    if (run.execution_status === 'blocked')
      return { record: { ...next, stage: 'blocked' }, budget };
    return {
      record: {
        ...next,
        stage: 'paying',
        paid_at: record.paid_at ?? new Date().toISOString(),
      },
      budget,
    };
  } catch (error) {
    return refused(record, error);
  }
}

/** Registra a aprovação da pessoa. O pagamento é uma etapa separada. */
export async function approvePurchase(
  api: CloudWiseApi,
  record: AnalysisRecord,
): Promise<PurchaseUpdate> {
  if (!record.order_id || !record.authorization_id) return { record, notice: NO_ANSWER };
  if (past(record.authorization_expires_at))
    return { record: { ...record, stage: 'expired' } };
  try {
    const auth = await api.approve(
      record.task_id,
      record.order_id,
      record.authorization_id,
    );
    return {
      record: {
        ...record,
        stage: 'paying',
        approved_at: auth.approved_at ?? new Date().toISOString(),
      },
    };
  } catch (error) {
    return refused(record, error);
  }
}

/**
 * Envia o pagamento autorizado. O backend assina no máximo uma vez por pedido,
 * e uma chamada sem resposta é tratada como possivelmente paga.
 */
export async function sendPayment(
  api: CloudWiseApi,
  record: AnalysisRecord,
): Promise<PurchaseUpdate> {
  if (!record.order_id || !record.authorization_id) return { record };
  try {
    await api.execute(record.task_id, record.order_id, record.authorization_id);
    return { record: { ...record, paid_at: record.paid_at ?? new Date().toISOString() } };
  } catch (error) {
    if (error instanceof ApiError && error.outcomeUnknown) return { record };
    return refused(record, error);
  }
}

/** Procura o pagamento já enviado. Nunca envia outro. */
export async function checkPayment(
  api: CloudWiseApi,
  record: AnalysisRecord,
): Promise<PurchaseUpdate> {
  const { order_id: orderId, task_id: taskId } = record;
  if (!orderId) return { record };
  try {
    await api.confirm(taskId, orderId);
    const result = await api.getResult(taskId, orderId);
    return { record: { ...record, stage: 'done' }, result };
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    if (error.status !== 409 && error.status !== 404) {
      return error.outcomeUnknown
        ? { record }
        : { record, notice: 'Não foi possível consultar este pagamento agora.' };
    }
  }
  try {
    const { phase } = await api.getPayment(taskId, orderId);
    return { record, notSent: phase === 'prepared' };
  } catch (error) {
    // Nenhum pagamento foi aberto para este pedido, então nada foi enviado.
    return { record, notSent: error instanceof ApiError && error.status === 404 };
  }
}
