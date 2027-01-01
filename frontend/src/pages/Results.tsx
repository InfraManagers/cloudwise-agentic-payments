import { Link } from 'react-router-dom';
import { Figure, PageTitle } from '../components/ui';
import {
  costPerThousand,
  formatBrl,
  formatBrlExact,
  formatInteger,
  formatUsdc,
} from '../domain/money';
import { latestByServer } from '../store/records';
import { useWorkspace } from '../store/workspace';

function Bar({
  label,
  cents,
  max,
  kind,
}: {
  label: string;
  cents: number;
  max: number;
  kind: string;
}) {
  return (
    <div className="kpi-bar">
      <span>{label}</span>
      <div>
        <i className={kind} style={{ width: `${(cents / max) * 75}%` }} />
        <b>{formatBrlExact(cents)}</b>
      </div>
    </div>
  );
}

export function Results() {
  const { records, results, loading } = useWorkspace();
  const all = records.flatMap((record) => {
    const result = results[record.task_id];
    return record.stage === 'done' && result ? [{ record, result }] : [];
  });
  // Só o plano mais novo de cada servidor conta como economia.
  const rows = latestByServer(all.map((x) => x.record)).flatMap((record) => {
    const result = results[record.task_id];
    return result ? [{ record, delivery: result.delivery }] : [];
  });

  if (rows.length === 0)
    return (
      <>
        <PageTitle title="Resultados">Custo por mil pedidos, antes e depois.</PageTitle>
        <section className="panel empty">
          {loading && records.length > 0 ? (
            <p role="status">Carregando...</p>
          ) : (
            <>
              <h2>Ainda não há plano comprado</h2>
              <p>Quando a primeira compra for concluída, a comparação aparece aqui.</p>
              <div>
                <Link className="button primary" to="/">
                  Ver recomendações
                </Link>
              </div>
            </>
          )}
        </section>
      </>
    );

  const measured = rows.filter((r) => r.record.monthly_requests);
  const sum = (pick: (r: (typeof rows)[number]) => number, list = rows) =>
    list.reduce((total, row) => total + pick(row), 0);
  const requests = sum((r) => r.record.monthly_requests ?? 0, measured);
  const before = costPerThousand(
    sum((r) => r.delivery.current_monthly_cost_brl_cents, measured),
    requests,
  );
  const after = costPerThousand(
    sum((r) => r.delivery.estimated_monthly_cost_brl_cents, measured),
    requests,
  );
  const savings = sum((r) => r.delivery.estimated_monthly_savings_brl_cents);
  const spent = all
    .reduce((t, x) => t + BigInt(x.result.payment.payment_terms.amount_units), 0n)
    .toString();

  return (
    <>
      <PageTitle title="Resultados">
        Estimativa com dados fictícios, válida depois que a empresa fizer as trocas.
      </PageTitle>
      {before !== null && after !== null && before > 0 && (
        <section className="panel summary" aria-labelledby="kpi-title">
          <div>
            <h2 id="kpi-title">Custo por mil pedidos</h2>
            <strong className="huge">{formatBrlExact(after)}</strong>
            <p>
              Era {formatBrlExact(before)}. Redução de{' '}
              {Math.round(((before - after) * 100) / before)}% com os mesmos{' '}
              {formatInteger(requests)} pedidos por mês.
            </p>
          </div>
          <div className="kpi-bars">
            <Bar label="Antes" cents={before} max={before} kind="spare" />
            <Bar label="Depois" cents={after} max={before} kind="used" />
          </div>
        </section>
      )}
      <section className="panel" aria-label="Resumo">
        <dl className="figures">
          <Figure label="Economia por mês" value={formatBrl(savings)} good />
          <Figure label="Economia em um ano" value={formatBrl(savings * 12)} good />
          <Figure label="Planos comprados" value={String(all.length)} />
          <Figure label="Gasto com planos" value={formatUsdc(spent)} />
        </dl>
      </section>
      <section className="panel" aria-labelledby="per-server">
        <h2 id="per-server">Por servidor</h2>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Servidor</th>
                <th scope="col" className="number">
                  Custo antes
                </th>
                <th scope="col" className="number">
                  Custo depois
                </th>
                <th scope="col" className="number">
                  Economia
                </th>
                <th scope="col" className="number">
                  Pedidos por mês
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ record, delivery: d }) => (
                <tr key={record.task_id}>
                  <th scope="row">{record.resource_id}</th>
                  <td className="number">
                    {formatBrl(d.current_monthly_cost_brl_cents)}
                  </td>
                  <td className="number">
                    {formatBrl(d.estimated_monthly_cost_brl_cents)}
                  </td>
                  <td className="number">
                    {formatBrl(d.estimated_monthly_savings_brl_cents)}
                  </td>
                  <td className="number">
                    {record.monthly_requests
                      ? formatInteger(record.monthly_requests)
                      : 'Não informado'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
