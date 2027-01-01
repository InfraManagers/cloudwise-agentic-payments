import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { Button, Field, Notice, PageTitle } from '../components/ui';
import { OVERSIZED, RIGHT_SIZED } from '../domain/examples';
import { formatInteger, parseBrl, parseDecimal } from '../domain/money';
import { useWorkspace, type ServerInput } from '../store/workspace';

const RESOURCES = [
  { id: 'memory', title: 'Memória', unit: 'GB' },
  { id: 'cpu', title: 'Processador', unit: 'vCPU' },
  { id: 'disk', title: 'Disco', unit: 'GB' },
] as const;
const COLUMNS = [
  { id: 'total', label: 'Contratado' },
  { id: 'peak', label: 'Pico de uso' },
  { id: 'min', label: 'Mínimo' },
] as const;

type Resource = (typeof RESOURCES)[number]['id'];
type Column = (typeof COLUMNS)[number]['id'];
type Key = 'name' | 'cost' | 'requests' | 'start' | 'end' | `${Resource}.${Column}`;
type Form = Partial<Record<Key, string>>;
type Errors = Partial<Record<Key, string>>;

export function toForm(server: ServerInput): Form {
  const a = server.assessment;
  const set = (r: Resource, total: number, peak: number, min: number): Form => ({
    [`${r}.total`]: String(total),
    [`${r}.peak`]: String(peak).replace('.', ','),
    [`${r}.min`]: String(min),
  });
  const { current_configuration: c, minimum_requirements: m, utilization: u } = a;
  return {
    name: server.resource_id,
    cost: (a.current_monthly_cost_brl_cents / 100).toFixed(2).replace('.', ','),
    requests: server.monthly_requests ? formatInteger(server.monthly_requests) : '',
    start: u.period_start.slice(0, 10),
    end: u.period_end.slice(0, 10),
    ...set('memory', c.memory_gib, u.peak_memory_gib_used, m.memory_gib),
    ...set('cpu', c.vcpu, u.peak_vcpu_used, m.vcpu),
    ...set('disk', c.storage_gib, u.peak_storage_gib_used, m.storage_gib),
  };
}

export function readForm(form: Form): { errors: Errors; server: ServerInput | null } {
  const errors: Errors = {};
  const text = (key: Key) => (form[key] ?? '').trim();

  const name = text('name');
  if (!/^[A-Za-z0-9._:-]{1,128}$/.test(name))
    errors.name = 'Use letras sem acento, números, ponto ou hífen, sem espaços.';

  const cost = parseBrl(text('cost'));
  if (cost === null || cost === 0) errors.cost = 'Informe um valor como 900,00.';

  const requests = text('requests') ? parseDecimal(text('requests'), 0) : null;
  if (text('requests') && !requests) errors.requests = 'Informe um número inteiro.';

  const start = text('start');
  const end = text('end');
  if (!start) errors.start = 'Informe a data.';
  if (!end) errors.end = 'Informe a data.';
  else if (start && end < start) errors.end = 'O fim vem antes do início.';

  const read = (r: Resource) => {
    const whole = (column: 'total' | 'min') => {
      const value = parseDecimal(text(`${r}.${column}`), 0);
      if (!value) errors[`${r}.${column}`] = 'Número inteiro';
      return value ?? 0;
    };
    const total = whole('total');
    const min = whole('min');
    const milli = parseDecimal(text(`${r}.peak`), 3);
    if (milli === null) errors[`${r}.peak`] = 'Informe o pico';
    else if (total && milli > total * 1000)
      errors[`${r}.peak`] = 'Maior que o contratado';
    return { total, min, peak: (milli ?? 0) / 1000 };
  };
  const memory = read('memory');
  const cpu = read('cpu');
  const disk = read('disk');

  if (Object.keys(errors).length > 0 || cost === null) return { errors, server: null };
  return {
    errors,
    server: {
      resource_id: name,
      monthly_requests: requests,
      assessment: {
        current_configuration: {
          vcpu: cpu.total,
          memory_gib: memory.total,
          storage_gib: disk.total,
        },
        current_monthly_cost_brl_cents: cost,
        minimum_requirements: {
          vcpu: cpu.min,
          memory_gib: memory.min,
          storage_gib: disk.min,
        },
        utilization: {
          period_start: `${start}T00:00:00Z`,
          period_end: `${end}T23:59:59Z`,
          peak_vcpu_used: cpu.peak,
          peak_memory_gib_used: memory.peak,
          peak_storage_gib_used: disk.peak,
        },
        constraints: [
          'Manter o serviço EC2.',
          'Validar desempenho antes de aplicar alterações.',
        ],
      },
    },
  };
}

export function AddServer() {
  const { analyze } = useWorkspace();
  const navigate = useNavigate();
  const [form, setForm] = useState<Form>({});
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState('');

  const bind = (key: Key) => ({
    value: form[key] ?? '',
    error: errors[key],
    onChange: (e: { target: { value: string } }) =>
      setForm((old) => ({ ...old, [key]: e.target.value })),
  });
  const fill = (server: ServerInput) => {
    setForm(toForm(server));
    setErrors({});
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    const { errors: found, server } = readForm(form);
    setErrors(found);
    setFailure('');
    if (!server) {
      setFailure('Confira os campos marcados.');
      return;
    }
    setBusy(true);
    try {
      const task = await analyze(server);
      void navigate(`/servidor/${task.task_id}`);
    } catch (e) {
      setFailure(
        e instanceof ApiError && e.status === 422
          ? 'O agente não aceitou estes números. Confira os campos.'
          : 'O agente não conseguiu analisar agora. Tente de novo em instantes.',
      );
      setBusy(false);
    }
  }

  return (
    <>
      <PageTitle title="Adicionar servidor">
        Diga o que a empresa contratou e o máximo que realmente usou.
      </PageTitle>
      <div className="examples">
        <span>Preencher com um exemplo:</span>
        <Button variant="secondary" onClick={() => fill(OVERSIZED)}>
          Servidor grande demais
        </Button>
        <Button variant="secondary" onClick={() => fill(RIGHT_SIZED)}>
          Servidor no tamanho certo
        </Button>
      </div>
      <form className="stack" noValidate onSubmit={(e) => void submit(e)}>
        <section className="panel grid-fields">
          <Field label="Nome do servidor" autoComplete="off" {...bind('name')} />
          <Field label="Custo por mês (R$)" inputMode="decimal" {...bind('cost')} />
          <Field
            label="Pedidos por mês (opcional)"
            inputMode="numeric"
            hint="Usado para calcular o custo por mil pedidos."
            {...bind('requests')}
          />
          <Field label="Uso medido desde" type="date" {...bind('start')} />
          <Field label="Até" type="date" {...bind('end')} />
        </section>
        <section className="panel">
          <div className="resources">
            {RESOURCES.map((r) => (
              <fieldset key={r.id}>
                <legend>
                  {r.title}, em {r.unit}
                </legend>
                {COLUMNS.map((c) => (
                  <Field
                    key={c.id}
                    label={c.label}
                    inputMode="decimal"
                    {...bind(`${r.id}.${c.id}`)}
                  />
                ))}
              </fieldset>
            ))}
          </div>
          <p className="hint">
            Mínimo é o menor tamanho com que o sistema ainda funciona, segundo o
            fabricante ou o seu time.
          </p>
        </section>
        {failure && <Notice tone="stop">{failure}</Notice>}
        <div>
          <Button type="submit" busy={busy}>
            {busy ? 'O agente está analisando...' : 'Analisar servidor'}
          </Button>
        </div>
      </form>
    </>
  );
}
