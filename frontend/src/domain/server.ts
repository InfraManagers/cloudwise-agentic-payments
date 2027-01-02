import type { Configuration, OfferEvaluation, Task } from '../api/types';
import type { Stage } from '../store/records';

export const recommended = (task: Task): OfferEvaluation | undefined =>
  task.analysis.decision.evaluations.find(
    (e) => e.offer_id === task.analysis.decision.recommended_offer_id,
  );

export const isRecommended = (task: Task): boolean =>
  task.analysis.decision.action === 'optimize' && recommended(task) !== undefined;

export function actionTitle(task: Task): string {
  const before = task.request.assessment.current_configuration.memory_gib;
  const after = recommended(task)?.target_configuration.memory_gib;
  if (after === undefined) return 'Manter como está';
  return after === before
    ? `Trocar por um plano mais barato de ${after} GB`
    : `Trocar ${before} GB por ${after} GB de memória`;
}

/** A opção mais barata que serviria, quando só falta ela voltar ao catálogo. */
export const waitingForCatalog = (task: Task): OfferEvaluation | undefined =>
  task.analysis.decision.action === 'maintain'
    ? task.analysis.decision.evaluations
        .filter(
          (e) =>
            e.technically_compatible && !e.available && e.monthly_savings_brl_cents > 0,
        )
        .sort((a, b) => a.monthly_cost_brl_cents - b.monthly_cost_brl_cents)[0]
    : undefined;

/** Motivo de cada opção na tabela de comparação, em linguagem simples. */
export function optionVerdict(
  option: OfferEvaluation,
  need: Configuration | null,
  chosen: boolean,
): string {
  const c = option.target_configuration;
  if (chosen) return 'Recomendada: cabe, com folga, pelo menor custo';
  if (need && c.memory_gib < need.memory_gib)
    return `Não serve: precisa de ${need.memory_gib} GB`;
  if (need && c.vcpu < need.vcpu) return `Não serve: precisa de ${need.vcpu} vCPU`;
  if (need && c.storage_gib < need.storage_gib)
    return `Não serve: precisa de ${need.storage_gib} GB de disco`;
  if (!option.available) return 'Fora do catálogo no momento';
  if (option.monthly_savings_brl_cents <= 0) return 'Não reduz o gasto atual';
  return 'Serve, mas custa mais do que a recomendada';
}

export const STAGE_LABEL: Record<Stage, { text: string; tone: Tone }> = {
  idle: { text: 'Para decidir', tone: 'neutral' },
  approval: { text: 'Falta sua aprovação', tone: 'warn' },
  declined: { text: 'Não comprada', tone: 'neutral' },
  blocked: { text: 'Bloqueada pela regra', tone: 'stop' },
  expired: { text: 'Prazo encerrado', tone: 'neutral' },
  paying: { text: 'Conferindo pagamento', tone: 'warn' },
  done: { text: 'Pago e entregue', tone: 'good' },
};
export type Tone = 'neutral' | 'warn' | 'stop' | 'good';

const dateTime = new Intl.DateTimeFormat('pt-BR', {
  day: '2-digit',
  month: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
});
/** "31/12 às 14h03" no fuso horário da pessoa. */
export function formatMoment(iso: string | null | undefined): string {
  if (!iso) return '';
  const p = Object.fromEntries(
    dateTime.formatToParts(new Date(iso)).map((x) => [x.type, x.value]),
  );
  return `${p.day}/${p.month} às ${p.hour}h${p.minute}`;
}
