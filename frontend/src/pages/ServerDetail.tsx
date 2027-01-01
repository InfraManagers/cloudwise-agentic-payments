import { Link, useParams } from 'react-router-dom';
import type { Configuration, DecisionAction, PurchaseResult, Task } from '../api/types';
import { CapacityBar } from '../components/CapacityBar';
import { Chat } from '../components/Chat';
import { Figure, Notice, PageTitle } from '../components/ui';
import { formatBrl } from '../domain/money';
import {
  actionTitle,
  isRecommended,
  optionVerdict,
  recommended,
  waitingForCatalog,
} from '../domain/server';
import { useWorkspace } from '../store/workspace';
import { PurchasePanel } from './PurchasePanel';

function Options({ task }: { task: Task }) {
  const { evaluations, required_capacity: need } = task.analysis.decision;
  const chosen = recommended(task)?.offer_id;
  if (evaluations.length === 0) return null;
  return (
    <section className="panel" aria-labelledby="options-title">
      <h2 id="options-title">Opções que o agente comparou</h2>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Memória</th>
              <th scope="col" className="number">
                Custo por mês
              </th>
              <th scope="col" className="number">
                Diferença
              </th>
              <th scope="col">Avaliação</th>
            </tr>
          </thead>
          <tbody>
            {[...evaluations]
              .sort((a, b) => a.monthly_cost_brl_cents - b.monthly_cost_brl_cents)
              .map((e) => {
                const best = e.offer_id === chosen;
                const saving = e.monthly_savings_brl_cents;
                return (
                  <tr
                    key={`${e.offer_id}-${e.offer_version}`}
                    className={best ? 'chosen' : undefined}
                  >
                    <th scope="row">{e.target_configuration.memory_gib} GB</th>
                    <td className="number">{formatBrl(e.monthly_cost_brl_cents)}</td>
                    <td className="number">
                      {saving === 0
                        ? formatBrl(0)
                        : saving > 0
                          ? `${formatBrl(saving)} a menos`
                          : `${formatBrl(-saving)} a mais`}
                    </td>
                    <td>{optionVerdict(e, need, best)}</td>
                  </tr>
                );
              })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Capacity({ task }: { task: Task }) {
  const { assessment } = task.request;
  const need = task.analysis.decision.required_capacity;
  const next = isRecommended(task) ? recommended(task)?.target_configuration : undefined;
  const { current_configuration: now, utilization: use } = assessment;
  if (!need) return null;
  const rows = [
    [
      'Memória (GB)',
      now.memory_gib,
      use.peak_memory_gib_used,
      need.memory_gib,
      next?.memory_gib,
    ],
    ['Processador (vCPU)', now.vcpu, use.peak_vcpu_used, need.vcpu, next?.vcpu],
    [
      'Disco (GB)',
      now.storage_gib,
      use.peak_storage_gib_used,
      need.storage_gib,
      next?.storage_gib,
    ],
  ] as const;
  return (
    <section className="panel" aria-labelledby="capacity-title">
      <h2 id="capacity-title">Do que o servidor precisa</h2>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Recurso</th>
              <th scope="col" className="number">
                Contratado
              </th>
              <th scope="col" className="number">
                Pico
              </th>
              <th scope="col" className="number">
                Precisa de
              </th>
              {next && (
                <th scope="col" className="number">
                  No plano
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, ...values]) => (
              <tr key={label}>
                <th scope="row">{label}</th>
                {values.map(
                  (value, index) =>
                    value !== undefined && (
                      <td key={index} className="number">
                        {value.toLocaleString('pt-BR')}
                      </td>
                    ),
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="hint">
        “Precisa de” é o pico com 20% de folga, ou o mínimo informado, o que for maior.
      </p>
    </section>
  );
}

/** O que o Buyer fez com o plano comprado. */
function Usage({ result, resource }: { result: PurchaseResult; resource: string }) {
  const { plan_usage: usage, delivery } = result;
  const size = (c: Configuration) => `${c.memory_gib} GB, ${c.vcpu} vCPU`;
  return (
    <section className="panel usage" aria-labelledby="usage-title">
      <h2 id="usage-title">O agente usou o plano no {resource}</h2>
      <p>
        Ele aplicou a troca em uma simulação e{' '}
        {usage.capacity_validation_passed
          ? 'confirmou que o novo tamanho atende ao servidor.'
          : 'não conseguiu confirmar que o novo tamanho atende.'}
      </p>
      <div className="before-after">
        <div>
          <span>Antes</span>
          <b>{size(delivery.previous_configuration)}</b>
          <span>{formatBrl(delivery.current_monthly_cost_brl_cents)} por mês</span>
        </div>
        <svg width="28" height="16" viewBox="0 0 28 16" aria-hidden="true">
          <path d="M1 8h25M19 1.5L26 8l-7 6.5" />
        </svg>
        <div className="after">
          <span>Depois</span>
          <b>{size(usage.simulated_configuration)}</b>
          <span>{formatBrl(delivery.estimated_monthly_cost_brl_cents)} por mês</span>
        </div>
      </div>
      <dl className="figures">
        <Figure
          label="Economia por mês"
          value={formatBrl(usage.estimated_monthly_savings_brl_cents)}
          good
        />
        <Figure
          label="Economia em um ano"
          value={formatBrl(usage.estimated_annual_savings_brl_cents)}
          good
        />
        <Figure
          label="Redução do custo"
          value={`${usage.estimated_savings_percentage.toLocaleString('pt-BR')}%`}
          good
        />
      </dl>
      <p className="hint">
        {usage.infrastructure_modified
          ? 'O servidor foi alterado.'
          : 'Nenhum servidor real foi alterado. A troca de verdade é feita pela empresa, com os passos abaixo.'}
      </p>
    </section>
  );
}

const GUIDANCE: Partial<Record<DecisionAction, string>> = {
  insufficient_data:
    'Os números informados não batem entre si. Confira o pico, o tamanho contratado e as datas, e analise de novo.',
  no_compatible_offer:
    'O servidor precisa de mais do que tem hoje, e nenhuma opção do catálogo atende gastando menos. Peça uma revisão técnica.',
};

function Plan({ result }: { result: PurchaseResult }) {
  const { delivery } = result;
  return (
    <section className="panel" aria-labelledby="plan-title">
      <h2 id="plan-title">Como fazer a troca</h2>
      <ol className="procedures">
        {delivery.procedures.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
      <h3>Confira antes</h3>
      <ul>
        {delivery.required_validations.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      <h3>Se algo der errado</h3>
      <p>{delivery.rollback_guidance}</p>
    </section>
  );
}

const lowerFirst = (text: string) => text.charAt(0).toLowerCase() + text.slice(1);

export function ServerDetail() {
  const { taskId = '' } = useParams();
  const { records, tasks, results, loading, api } = useWorkspace();
  const record = records.find((r) => r.task_id === taskId);
  const task = tasks[taskId];
  const back = (
    <Link className="back" to="/">
      Voltar às recomendações
    </Link>
  );

  if (!record || !task)
    return (
      <>
        {back}
        {loading && record ? (
          <p role="status">Carregando a análise...</p>
        ) : (
          <PageTitle title="Análise não encontrada">
            Ela pode ter sido feita em outro navegador ou por outra empresa.
          </PageTitle>
        )}
      </>
    );

  const { assessment } = task.request;
  const offer = isRecommended(task) ? recommended(task) : undefined;
  const result = results[taskId];
  const peak = assessment.utilization.peak_memory_gib_used;
  const now = assessment.current_configuration.memory_gib;
  const next = offer?.target_configuration.memory_gib ?? 0;
  const savings = task.analysis.decision.monthly_savings_brl_cents;
  const guidance = GUIDANCE[task.analysis.decision.action];
  const waiting = waitingForCatalog(task);
  const done = record.stage === 'done';

  return (
    <>
      {back}
      <PageTitle
        title={
          done
            ? `${record.resource_id}: plano comprado e usado`
            : `${record.resource_id}: ${lowerFirst(actionTitle(task))}`
        }
      >
        {done
          ? 'O agente pagou, recebeu o plano e conferiu o resultado.'
          : `No momento mais cheio, o servidor usou ${peak.toLocaleString('pt-BR')} GB de memória.`}
      </PageTitle>
      <div className="detail">
        <div className="stack">
          {result && <Usage result={result} resource={record.resource_id} />}
          {result && <Plan result={result} />}
          {guidance && (
            <Notice>
              {guidance} <Link to="/adicionar">Informar o servidor de novo</Link>
            </Notice>
          )}
          {waiting && (
            <Notice>
              Uma opção de {waiting.target_configuration.memory_gib} GB serviria e custa{' '}
              {formatBrl(waiting.monthly_savings_brl_cents)} a menos por mês, mas está
              fora do catálogo agora. Analise o servidor de novo mais tarde.
            </Notice>
          )}
          {!result && (
            <section className="panel" aria-label="Custo e memória">
              <dl className="figures">
                <Figure
                  label="Custo hoje"
                  value={formatBrl(assessment.current_monthly_cost_brl_cents)}
                />
                {offer && (
                  <>
                    <Figure
                      label="Depois da troca"
                      value={formatBrl(offer.monthly_cost_brl_cents)}
                    />
                    <Figure label="Economia por mês" value={formatBrl(savings)} good />
                  </>
                )}
              </dl>
              <CapacityBar
                label={`Hoje: ${now} GB contratados`}
                used={peak}
                total={now}
                scale={Math.max(now, next)}
              />
              {offer && (
                <CapacityBar
                  label={`Recomendado: ${next} GB`}
                  used={peak}
                  total={next}
                  scale={Math.max(now, next)}
                />
              )}
              {offer && (
                <p className="hint">
                  Economia estimada com dados fictícios. Ela só começa depois que a
                  empresa fizer a troca.
                </p>
              )}
            </section>
          )}
          <Capacity task={task} />
          <Options task={task} />
        </div>
        <div className="stack">
          {offer && !(done && !result) && (
            <PurchasePanel key={taskId} record={record} task={task} result={result} />
          )}
          {done && !result && !loading && (
            <Notice>
              O pagamento já foi confirmado, mas o comprovante não pôde ser lido agora.
              Recarregue a página para tentar de novo.
            </Notice>
          )}
          <Chat key={`chat-${taskId}-${api.simulation ? 's' : 'b'}`} task={task} />
        </div>
      </div>
    </>
  );
}
