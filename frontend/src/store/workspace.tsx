import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import type { CloudWiseApi } from '../api/client';
import type { Assessment, Company, PurchaseResult, Task } from '../api/types';
import type { PurchaseUpdate } from './purchase';
import {
  loadWorkspace,
  saveWorkspace,
  type AnalysisRecord,
  type Workspace,
} from './records';

interface WorkspaceContext extends Workspace {
  api: CloudWiseApi;
  company: Company;
  tasks: Record<string, Task>;
  results: Record<string, PurchaseResult>;
  loading: boolean;
  /** Quantas análises guardadas não puderam ser lidas da API. */
  unavailable: number;
  reload(): void;
  signOut(): void;
  analyze(server: ServerInput): Promise<Task>;
  apply(update: PurchaseUpdate): void;
}

export interface ServerInput {
  resource_id: string;
  monthly_requests: number | null;
  assessment: Assessment;
}

const Context = createContext<WorkspaceContext | null>(null);

export function useWorkspace(): WorkspaceContext {
  const value = useContext(Context);
  if (!value) throw new Error('useWorkspace precisa de um WorkspaceProvider');
  return value;
}

interface Props {
  api: CloudWiseApi;
  company: Company;
  signOut(): void;
  children: ReactNode;
}

export function WorkspaceProvider({ api, company, signOut, children }: Props) {
  const [workspace, setWorkspace] = useState(() => loadWorkspace(company.company_id));
  const [tasks, setTasks] = useState<Record<string, Task>>({});
  const [results, setResults] = useState<Record<string, PurchaseResult>>({});
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const initial = useRef(workspace.records);

  useEffect(() => {
    saveWorkspace(company.company_id, workspace);
    initial.current = workspace.records;
  }, [company.company_id, workspace]);

  useEffect(() => {
    let active = true;
    const records = initial.current;
    async function load() {
      const read = await Promise.allSettled(records.map((r) => api.getTask(r.task_id)));
      const paid = await Promise.allSettled(
        records
          .filter((r) => r.stage === 'done' && r.order_id)
          .map((r) => api.getResult(r.task_id, r.order_id ?? '')),
      );
      if (!active) return;
      const found = read.flatMap((r) => (r.status === 'fulfilled' ? [r.value] : []));
      const receipts = paid.flatMap((r) => (r.status === 'fulfilled' ? [r.value] : []));
      setTasks((old) => ({
        ...old,
        ...Object.fromEntries(found.map((t) => [t.task_id, t])),
      }));
      setResults((old) => ({
        ...old,
        ...Object.fromEntries(receipts.map((r) => [r.order.task_id, r])),
      }));
      setUnavailable(read.length - found.length + paid.length - receipts.length);
      setLoading(false);
    }
    void load();
    return () => {
      active = false;
    };
  }, [api, attempt]);

  const analyze = useCallback(
    async (server: ServerInput) => {
      const task = await api.createTask({
        resource_id: server.resource_id,
        assessment: server.assessment,
      });
      const record: AnalysisRecord = {
        task_id: task.task_id,
        resource_id: task.resource_id,
        created_at: task.created_at,
        monthly_requests: server.monthly_requests,
        stage: 'idle',
      };
      setTasks((old) => ({ ...old, [task.task_id]: task }));
      setWorkspace((old) => ({ ...old, records: [record, ...old.records] }));
      return task;
    },
    [api],
  );

  const apply = useCallback(({ record, budget, result }: PurchaseUpdate) => {
    setWorkspace((old) => ({
      budget: budget ?? old.budget,
      records: old.records.map((r) => (r.task_id === record.task_id ? record : r)),
    }));
    if (result) setResults((old) => ({ ...old, [record.task_id]: result }));
  }, []);

  const value = useMemo<WorkspaceContext>(
    () => ({
      ...workspace,
      api,
      company,
      tasks,
      results,
      loading,
      unavailable,
      reload: () => {
        setLoading(true);
        setAttempt((n) => n + 1);
      },
      signOut,
      analyze,
      apply,
    }),
    [
      workspace,
      api,
      company,
      tasks,
      results,
      loading,
      unavailable,
      signOut,
      analyze,
      apply,
    ],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
