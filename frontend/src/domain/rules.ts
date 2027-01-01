import type { Assessment, Budget, Configuration, PurchaseRules } from '../api/types';

const MARGIN_PERCENT = 20;

/** O maior entre o mínimo e o pico mais 20%, arredondado para cima. */
export function requiredAmount(minimum: number, peak: number): number {
  // O pico pode ter casas decimais, por isso a escala antes de arredondar.
  const scaled = Math.round(peak * 1000) * (100 + MARGIN_PERCENT);
  return Math.max(minimum, Math.ceil(scaled / 100_000));
}

/** Nulo quando os números se contradizem. Segue buyer/services/capacity.py. */
export function requiredCapacity(assessment: Assessment): Configuration | null {
  const { current_configuration: now, minimum_requirements: min } = assessment;
  const use = assessment.utilization;
  if (new Date(use.period_start) >= new Date(use.period_end)) return null;
  if (
    use.peak_vcpu_used > now.vcpu ||
    use.peak_memory_gib_used > now.memory_gib ||
    use.peak_storage_gib_used > now.storage_gib
  )
    return null;
  return {
    vcpu: requiredAmount(min.vcpu, use.peak_vcpu_used),
    memory_gib: requiredAmount(min.memory_gib, use.peak_memory_gib_used),
    storage_gib: requiredAmount(min.storage_gib, use.peak_storage_gib_used),
  };
}

export type RuleOutcome =
  | { status: 'eligible' | 'approval_required' }
  | { status: 'blocked'; reason: 'purchase_limit_exceeded' | 'insufficient_budget' };

/** Mesma ordem de verificações de payments/policy.py. */
export function evaluateRules(
  amount: number,
  rules: PurchaseRules,
  budget: Pick<Budget, 'confirmed_units' | 'reserved_units'>,
): RuleOutcome {
  if (amount > rules.max_purchase_units)
    return { status: 'blocked', reason: 'purchase_limit_exceeded' };
  const free = rules.total_budget_units - budget.confirmed_units - budget.reserved_units;
  if (amount > free) return { status: 'blocked', reason: 'insufficient_budget' };
  return {
    status: amount > rules.automatic_limit_units ? 'approval_required' : 'eligible',
  };
}
