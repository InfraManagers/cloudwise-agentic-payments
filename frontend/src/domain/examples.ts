import type { ServerInput } from '../store/workspace';

const example = (
  resource_id: string,
  memory: number,
  peak: number,
  minimum: number,
  cost: number,
  monthly_requests: number,
): ServerInput => ({
  resource_id,
  monthly_requests,
  assessment: {
    current_configuration: { vcpu: 8, memory_gib: memory, storage_gib: 100 },
    current_monthly_cost_brl_cents: cost,
    minimum_requirements: { vcpu: 8, memory_gib: minimum, storage_gib: 100 },
    utilization: {
      period_start: '2026-12-01T00:00:00Z',
      period_end: '2026-12-29T23:59:59Z',
      peak_vcpu_used: 4,
      peak_memory_gib_used: peak,
      peak_storage_gib_used: 60,
    },
    constraints: [
      'Manter o serviço EC2.',
      'Validar desempenho antes de aplicar alterações.',
    ],
  },
});

/** Servidores fictícios usados na demonstração. */
export const OVERSIZED = example('web-01', 32, 13, 16, 90_000, 300_000);
export const RIGHT_SIZED = example('blog-04', 16, 12, 16, 72_000, 90_000);
export const EXAMPLES: ServerInput[] = [
  RIGHT_SIZED,
  example('api-03', 16, 6, 8, 62_000, 410_000),
  example('loja-02', 32, 12, 16, 86_000, 250_000),
  OVERSIZED,
];
