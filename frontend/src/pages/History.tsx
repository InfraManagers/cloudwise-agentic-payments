import { Link } from 'react-router-dom';
import { Notice, PageTitle, Tag } from '../components/ui';
import { formatUsdc } from '../domain/money';
import { actionTitle, formatMoment, isRecommended, STAGE_LABEL } from '../domain/server';
import type { AnalysisRecord } from '../store/records';
import { useWorkspace } from '../store/workspace';

function authorizedBy(record: AnalysisRecord): string {
  if (record.stage === 'paying' || record.stage === 'done')
    return record.human_approval === false ? 'Agente, pela regra' : 'Você';
  return 'Ninguém';
}

function paid(record: AnalysisRecord): string {
  if (record.stage === 'done') return formatUsdc(record.plan_units ?? 0);
  return record.stage === 'paying' ? 'Em conferência' : 'Nada pago';
}

export function History() {
  const { records, tasks, loading } = useWorkspace();
  const rows = [...records].sort((a, b) => b.created_at.localeCompare(a.created_at));
  return (
    <>
      <PageTitle title="Histórico">
        O que o agente analisou e o que foi autorizado, pago e entregue.
      </PageTitle>
      <Notice tone="neutral">
        Aparecem aqui as análises feitas neste navegador. As feitas em outro computador
        ficam guardadas no sistema, mas ainda não podem ser listadas.
      </Notice>
      <section className="panel">
        {rows.length === 0 ? (
          <p>
            Nada por aqui ainda. <Link to="/adicionar">Adicione um servidor</Link> para o
            agente analisar.
          </p>
        ) : (
          <div className="scroll">
            <table className="wide">
              <thead>
                <tr>
                  <th scope="col">Servidor</th>
                  <th scope="col">Recomendação</th>
                  <th scope="col">Quem autorizou</th>
                  <th scope="col" className="number">
                    Valor pago
                  </th>
                  <th scope="col">Situação</th>
                  <th scope="col">Detalhes</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((record) => {
                  const task = tasks[record.task_id];
                  const buyable = task ? isRecommended(task) : record.stage !== 'idle';
                  const stage = STAGE_LABEL[record.stage];
                  return (
                    <tr key={record.task_id}>
                      <th scope="row">
                        {record.resource_id}
                        <small>{formatMoment(record.created_at)}</small>
                      </th>
                      <td>
                        {task
                          ? actionTitle(task)
                          : loading
                            ? 'Carregando...'
                            : 'Indisponível'}
                      </td>
                      <td>{buyable ? authorizedBy(record) : 'Não precisa'}</td>
                      <td className="number">{buyable ? paid(record) : 'Sem compra'}</td>
                      <td>
                        {buyable ? (
                          <Tag tone={stage.tone}>{stage.text}</Tag>
                        ) : (
                          <Tag tone="neutral">Nada a comprar</Tag>
                        )}
                      </td>
                      <td>
                        <Link
                          to={`/servidor/${record.task_id}`}
                          aria-label={`${record.stage === 'done' ? 'Comprovante' : 'Abrir'} de ${record.resource_id}`}
                        >
                          {record.stage === 'done' ? 'Comprovante' : 'Abrir'}
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
