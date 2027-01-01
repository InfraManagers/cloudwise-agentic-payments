import type { Budget } from '../api/types';
import { readJson, writeJson } from './storage';

export type Stage =
  'idle' | 'approval' | 'declined' | 'blocked' | 'expired' | 'paying' | 'done';

/**
 * O que o navegador lembra de cada análise. A API do Buyer ainda não lista as
 * análises, então aqui ficam os códigos; os números são lidos de novo da API.
 */
export interface AnalysisRecord {
  task_id: string;
  resource_id: string;
  created_at: string;
  /** Usado só no custo por mil pedidos. Não faz parte do contrato da API. */
  monthly_requests: number | null;
  stage: Stage;
  order_id?: string;
  plan_units?: string;
  authorization_id?: string;
  authorization_expires_at?: string;
  /** Falso quando o agente comprou dentro do limite automático. */
  human_approval?: boolean;
  requested_at?: string;
  approved_at?: string;
  paid_at?: string;
}

export interface Workspace {
  records: AnalysisRecord[];
  budget: Budget | null;
}

const key = (companyId: string) => `cloudwise.workspace.v1.${companyId}`;

export const loadWorkspace = (companyId: string): Workspace =>
  readJson(key(companyId), { records: [], budget: null });

export const saveWorkspace = (companyId: string, workspace: Workspace): void =>
  writeJson(key(companyId), workspace);

/** A análise mais nova de cada servidor, da mais nova para a mais antiga. */
export function latestByServer(records: AnalysisRecord[]): AnalysisRecord[] {
  const seen = new Set<string>();
  return [...records]
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .filter((r) => !seen.has(r.resource_id) && seen.add(r.resource_id));
}
