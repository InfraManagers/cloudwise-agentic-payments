import { useState } from 'react';
import { Link } from 'react-router-dom';
import type { Task } from '../api/types';
import { Button, Figure, Notice, PageTitle, Tag } from '../components/ui';
import { EXAMPLES } from '../domain/examples';
import { formatBrl } from '../domain/money';
import {
  actionTitle,
  isRecommended,
  STAGE_LABEL,
  waitingForCatalog,
} from '../domain/server';
import { latestByServer, type AnalysisRecord } from '../store/records';
import { useWorkspace } from '../store/workspace';

interface Row {
  record: AnalysisRecord;
  task: Task;
}

type Filter = 'all' | 'open' | 'bought' | 'keep';
const FILTERS: { id: Filter; label: string; test(row: Row): boolean }[] = [
  { id: 'all', label: 'Todos', test: () => true },
  {
    id: 'open',
    label: 'Para decidir',
    test: ({ task, record }) => isRecommended(task) && record.stage !== 'done',
  },
  {
    id: 'bought',
    label: 'Plano comprado',
    test: ({ record }) => record.stage === 'done',
  },
  { id: 'keep', label: 'Sem mudança', test: ({ task }) => !isRecommended(task) },
];

const currentCost = (task: Task) =>
  task.request.assessment.current_monthly_cost_brl_cents;

const KEEP_REASON: Record<string, string> = {
  maintain: 'Já está no tamanho certo',
  no_compatible_offer: 'Servidor apertado, peça revisão técnica',
  insufficient_data: 'Os números informados não batem',
};

function Summary({ rows }: { rows: Row[] }) {
  const total = rows.reduce((sum, { task }) => sum + currentCost(task), 0);
  const savings = rows.reduce(
    (sum, { task }) => sum + task.analysis.decision.monthly_savings_brl_cents,
    0,
  );
  const count = rows.filter(({ task }) => isRecommended(task)).length;
  return (
    <section className="panel summary" aria-labelledby="summary-title">
      <div>
        <h2 id="summary-title">Economia possível por mês</h2>
        <strong className="huge">{formatBrl(savings)}</strong>
        <p>
          Em {count} de {rows.length}{' '}
          {rows.length === 1 ? 'servidor analisado' : 'servidores analisados'}.
        </p>
      </div>
      <div>
        <p>
          <b>Gasto atual: {formatBrl(total)} por mês</b>
        </p>
        <div className="bar tall" aria-hidden="true">
          <span
            className="used"
            style={{ width: `${((total - savings) / (total || 1)) * 100}%` }}
          />
          <span
            className="spare"
            style={{ width: `${(savings / (total || 1)) * 100}%` }}
          />
        </div>
        <p className="bar-legend">
          <span>
            <i className="key used" /> {formatBrl(total - savings)} continuam necessários
          </span>
          <span>
            <i className="key spare" /> {formatBrl(savings)} sobrando
          </span>
        </p>
      </div>
    </section>
  );
}

function Card({ record, task }: Row) {
  const offer = isRecommended(task);
  const { current_configuration: now } = task.request.assessment;
  const stage = STAGE_LABEL[record.stage];
  return (
    <li>
      <Link className="card" to={`/servidor/${record.task_id}`}>
        <div className="card-main">
          <h3>{actionTitle(task)}</h3>
          <p className="chips">
            <b>{record.resource_id}</b>
            <span>EC2</span>
            <span>{now.vcpu} vCPU</span>
            <span>{now.memory_gib} GB</span>
            <span>
              Pico de{' '}
              {task.request.assessment.utilization.peak_memory_gib_used.toLocaleString(
                'pt-BR',
              )}{' '}
              GB
            </span>
          </p>
          {offer ? (
            <Tag tone={stage.tone}>{stage.text}</Tag>
          ) : (
            <Tag tone="neutral">
              {waitingForCatalog(task)
                ? 'Há opção mais barata, mas fora do catálogo agora'
                : KEEP_REASON[task.analysis.decision.action]}
            </Tag>
          )}
        </div>
        <dl>
          <Figure label="Custo por mês" value={formatBrl(currentCost(task))} />
          <Figure
            label="Economia possível"
            value={
              offer
                ? formatBrl(task.analysis.decision.monthly_savings_brl_cents)
                : 'Nenhuma'
            }
            good={offer}
          />
        </dl>
        <span className="card-arrow" aria-hidden="true">
          <svg width="12" height="20" viewBox="0 0 12 20">
            <path d="M2 2l8 8-8 8" />
          </svg>
        </span>
      </Link>
    </li>
  );
}

/** Analisa os exemplos um por vez e continua contando depois do primeiro resultado. */
function useExamples() {
  const { analyze, records } = useWorkspace();
  const [progress, setProgress] = useState<number | null>(null);
  const [failed, setFailed] = useState(false);

  async function load() {
    setFailed(false);
    // Uma por vez: o backend aceita poucas análises ao mesmo tempo.
    for (const [index, example] of EXAMPLES.entries()) {
      if (records.some((r) => r.resource_id === example.resource_id)) continue;
      setProgress(index + 1);
      try {
        await analyze(example);
      } catch {
        setFailed(true);
        break;
      }
    }
    setProgress(null);
  }

  return { progress, failed, load };
}

function Empty({ progress, failed, load }: ReturnType<typeof useExamples>) {
  return (
    <section className="panel empty">
      <h2>Nenhum servidor analisado ainda</h2>
      <p>
        Informe um servidor da empresa, ou use os exemplos prontos para conhecer a tela.
      </p>
      {failed && (
        <Notice tone="stop">O agente não conseguiu analisar agora. Tente de novo.</Notice>
      )}
      <div className="actions">
        <Link className="button primary" to="/adicionar">
          Adicionar servidor
        </Link>
        <Button variant="secondary" busy={progress !== null} onClick={() => void load()}>
          {progress === null
            ? 'Usar 4 servidores de exemplo'
            : `Analisando ${progress} de ${EXAMPLES.length}...`}
        </Button>
      </div>
    </section>
  );
}

export function Recommendations() {
  const { records, tasks, loading, unavailable, reload } = useWorkspace();
  const examples = useExamples();
  const [filter, setFilter] = useState<Filter>('all');
  const [search, setSearch] = useState('');

  const rows = latestByServer(records)
    .flatMap((record) => {
      const task = tasks[record.task_id];
      return task ? [{ record, task }] : [];
    })
    .sort(
      (a, b) =>
        b.task.analysis.decision.monthly_savings_brl_cents -
        a.task.analysis.decision.monthly_savings_brl_cents,
    );
  const active = FILTERS.find((f) => f.id === filter);
  const term = search.trim().toLowerCase();
  const shown = rows.filter(
    (row) => active?.test(row) && row.record.resource_id.toLowerCase().includes(term),
  );

  return (
    <>
      <PageTitle title="Recomendações">
        O agente compara o que cada servidor usa com o que a empresa paga.
      </PageTitle>
      {unavailable > 0 && !loading && (
        <Notice>
          Não foi possível ler {unavailable}{' '}
          {unavailable === 1 ? 'registro salvo' : 'registros salvos'}.{' '}
          <button type="button" className="link" onClick={reload}>
            Tentar de novo
          </button>
        </Notice>
      )}
      {loading && records.length > 0 ? (
        <p role="status">Carregando as análises...</p>
      ) : rows.length === 0 ? (
        <Empty {...examples} />
      ) : (
        <>
          {examples.progress !== null && (
            <Notice tone="neutral">
              Analisando {examples.progress} de {EXAMPLES.length} servidores de exemplo...
            </Notice>
          )}
          {examples.failed && (
            <Notice tone="stop">
              O agente parou antes de analisar todos os exemplos.{' '}
              <button type="button" className="link" onClick={() => void examples.load()}>
                Continuar
              </button>
            </Notice>
          )}
          <Summary rows={rows} />
          <div className="toolbar">
            <div className="tabs" role="group" aria-label="Filtrar servidores">
              {FILTERS.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  aria-pressed={f.id === filter}
                  onClick={() => setFilter(f.id)}
                >
                  {f.label} <span>{rows.filter((row) => f.test(row)).length}</span>
                </button>
              ))}
            </div>
            <input
              type="search"
              aria-label="Buscar servidor"
              placeholder="Buscar servidor"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          {shown.length > 0 ? (
            <ul className="cards">
              {shown.map((row) => (
                <Card key={row.record.task_id} {...row} />
              ))}
            </ul>
          ) : (
            <p className="nothing">Nenhum servidor nesta lista.</p>
          )}
        </>
      )}
    </>
  );
}
