import { useState, type FormEvent, type ReactNode } from 'react';
import type { SimulationControls } from '../api/client';
import { Button, Field, Figure, Notice, PageTitle } from '../components/ui';
import { formatUsdc, parseUsdc, unitsToDecimal } from '../domain/money';
import { clearAll } from '../store/storage';
import { useWorkspace } from '../store/workspace';

function Band({
  kind,
  condition,
  outcome,
  detail,
}: {
  kind: 'good' | 'neutral' | 'stop';
  condition: ReactNode;
  outcome: string;
  detail: string;
}) {
  return (
    <li className={`band ${kind}`}>
      <div>{condition}</div>
      <div>
        <strong>{outcome}</strong>
        <p>{detail}</p>
      </div>
    </li>
  );
}

const AUTO = {
  kind: 'good',
  outcome: 'Agente compra sozinho',
  detail: 'Você só recebe o comprovante.',
} as const;
const ASK = {
  kind: 'neutral',
  outcome: 'Agente pede sua aprovação',
  detail: 'Sem ela, nada é pago.',
} as const;
const STOP = {
  kind: 'stop',
  outcome: 'Compra bloqueada',
  detail: 'Nem uma aprovação libera. Só mudando a regra.',
} as const;

function SimulatedRules({ simulation }: { simulation: SimulationControls }) {
  const [values, setValues] = useState(() => {
    const r = simulation.getRules();
    return {
      auto: unitsToDecimal(r.automatic_limit_units),
      max: unitsToDecimal(r.max_purchase_units),
      total: unitsToDecimal(r.total_budget_units),
    };
  });
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const bind = (key: keyof typeof values) => ({
    value: values[key],
    inputMode: 'decimal' as const,
    suffix: 'USDC',
    onChange: (e: { target: { value: string } }) => {
      setMessage(null);
      setValues((old) => ({ ...old, [key]: e.target.value }));
    },
  });

  function save(event: FormEvent) {
    event.preventDefault();
    const auto = parseUsdc(values.auto);
    const max = parseUsdc(values.max);
    const total = parseUsdc(values.total);
    if (auto === null || max === null || total === null)
      return setMessage({ ok: false, text: 'Use valores como 0,50 ou 5,00.' });
    if (auto > max)
      return setMessage({
        ok: false,
        text: 'O valor para comprar sozinho não pode passar do máximo por compra.',
      });
    simulation.saveRules({
      automatic_limit_units: auto,
      max_purchase_units: max,
      total_budget_units: total,
    });
    setMessage({ ok: true, text: 'Valores salvos. Valem para as próximas compras.' });
  }

  return (
    <form className="panel demo" onSubmit={save} aria-labelledby="demo-title">
      <h2 id="demo-title">Só na demonstração: trocar os valores</h2>
      <p>
        Serve para apresentar cada situação. No sistema real esta parte não existe, porque
        os valores ficam no servidor.
      </p>
      <div className="grid-fields">
        <Field label="Limite automático" {...bind('auto')} />
        <Field label="Máximo por compra" {...bind('max')} />
        <Field label="Orçamento total" {...bind('total')} />
      </div>
      <p className="hint">
        Cada plano custa 1,00 USDC. Com máximo de 0,80 a compra é bloqueada. Com limite
        automático de 1,00 o agente compra sozinho.
      </p>
      {message && <Notice tone={message.ok ? 'neutral' : 'stop'}>{message.text}</Notice>}
      <div className="actions">
        <Button type="submit">Salvar valores</Button>
        <Button
          variant="quiet"
          onClick={() => {
            clearAll();
            window.location.reload();
          }}
        >
          Recomeçar a demonstração do zero
        </Button>
      </div>
    </form>
  );
}

function CurrentRules() {
  const { budget } = useWorkspace();
  return (
    <>
      <section className="panel" aria-labelledby="bands">
        <h2 id="bands">Quando o agente quiser comprar um plano</h2>
        <ul className="bands">
          <Band {...AUTO} condition={<b>Se couber no limite automático</b>} />
          <Band {...ASK} condition={<b>Se passar dele, até o máximo por compra</b>} />
          <Band {...STOP} condition={<b>Se passar do máximo ou do orçamento</b>} />
        </ul>
        <p className="hint">
          Os valores são definidos pelo time do CloudWise e ficam guardados no servidor. A
          empresa ainda não consegue vê-los nem mudá-los por aqui.
        </p>
      </section>
      <section className="panel" aria-labelledby="checks-title">
        <h2 id="checks-title">O que o sistema confere antes de cada pagamento</h2>
        <ul>
          <li>Se a pessoa é dona da empresa e da análise.</li>
          <li>Se o plano está no catálogo e disponível.</li>
          <li>
            Se o dinheiro vai para a carteira do vendedor permitido, na rede de teste.
          </li>
          <li>Se há orçamento, contando o que já está reservado.</li>
          <li>Se a autorização ainda vale. Ela dura até 15 minutos.</li>
        </ul>
      </section>
      <section className="panel" aria-labelledby="budget-title">
        <h2 id="budget-title">Orçamento para planos</h2>
        {budget ? (
          <>
            <dl className="figures">
              <Figure label="Total" value={formatUsdc(budget.total_budget_units)} />
              <Figure label="Já gasto" value={formatUsdc(budget.confirmed_units)} />
              <Figure label="Reservado" value={formatUsdc(budget.reserved_units)} />
            </dl>
            <p className="hint">
              Valores lidos no último pedido de compra, antes do pagamento.
            </p>
          </>
        ) : (
          <p>Aparece aqui depois do primeiro pedido de compra.</p>
        )}
      </section>
    </>
  );
}

/** O time usa estes códigos para liberar as compras da empresa no servidor. */
function CompanyCodes() {
  const { company } = useWorkspace();
  const [message, setMessage] = useState('');

  async function copy() {
    try {
      await navigator.clipboard.writeText(
        `company_id: ${company.company_id}\nowner_user_id: ${company.owner_user_id}`,
      );
      setMessage('Códigos copiados.');
    } catch {
      setMessage('Não foi possível copiar. Selecione os códigos acima.');
    }
  }

  return (
    <section className="panel" aria-labelledby="codes-title">
      <h2 id="codes-title">Códigos para liberar as compras</h2>
      <p>
        O time do CloudWise precisa destes códigos para configurar os limites da empresa.
        Eles não são senhas.
      </p>
      <dl className="codes">
        <dt>Empresa (company_id)</dt>
        <dd>{company.company_id}</dd>
        <dt>Dono (owner_user_id)</dt>
        <dd>{company.owner_user_id}</dd>
      </dl>
      <div className="actions">
        <Button variant="secondary" onClick={() => void copy()}>
          Copiar os códigos
        </Button>
      </div>
      {message && <Notice tone="neutral">{message}</Notice>}
    </section>
  );
}

export function Rules() {
  const { api } = useWorkspace();
  return (
    <>
      <PageTitle title="Regras de compra">
        Quando o agente compra sozinho, quando pede sua aprovação e quando para. A
        conversa não muda estas regras.
      </PageTitle>
      <CurrentRules />
      {api.simulation ? <SimulatedRules simulation={api.simulation} /> : <CompanyCodes />}
    </>
  );
}
