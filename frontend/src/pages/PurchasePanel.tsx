import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import type { PurchaseResult, Task } from '../api/types';
import { Timeline, type Step } from '../components/Timeline';
import { Button, Notice } from '../components/ui';
import { formatInteger, formatUsdc } from '../domain/money';
import { formatMoment } from '../domain/server';
import {
  approvePurchase,
  checkPayment,
  requestPurchase,
  sendPayment,
  type PurchaseUpdate,
} from '../store/purchase';
import type { AnalysisRecord } from '../store/records';
import { useWorkspace } from '../store/workspace';

const CHECK_EVERY_MS = 6_000;
const AUTOMATIC_CHECKS = 10;

/** Eventos gravados pelo backend no registro do pagamento. */
const AUDIT: Record<string, string> = {
  payment_created: 'Pagamento registrado',
  signature_claimed: 'Autorização usada para assinar',
  submission_started: 'Pagamento enviado',
  payment_verified: 'Pagamento conferido',
  delivery_persisted: 'Plano guardado',
};

function useSteps(record: AnalysisRecord, task: Task, result?: PurchaseResult): Step[] {
  const { stage } = record;
  const price = record.plan_units ? `${formatUsdc(record.plan_units)} de teste` : null;
  const wait = (title: string, detail?: string): Step => ({
    state: 'wait',
    title,
    ...(detail ? { detail } : {}),
  });
  const steps: Step[] = [
    {
      state: 'ok',
      title: 'Agente analisou o servidor',
      detail: formatMoment(task.created_at),
    },
    {
      state: 'ok',
      title: 'Plano de troca encontrado',
      detail: price ? `Custa ${price}` : 'O preço aparece ao pedir a compra',
    },
  ];
  const delivery = wait('Plano entregue e usado pelo agente');

  if (stage === 'idle')
    return [...steps, wait('Autorização'), wait('Pagamento'), delivery];
  if (stage === 'approval')
    return [
      ...steps,
      {
        state: 'now',
        title: 'Falta a sua aprovação',
        detail: `O valor passa do que o agente pode comprar sozinho. Responda até ${formatMoment(record.authorization_expires_at)}.`,
      },
      wait('Pagamento', 'Para o Seller CloudWise'),
      delivery,
    ];
  if (stage === 'declined')
    return [
      ...steps,
      { state: 'stop', title: 'Você decidiu não comprar' },
      wait('Pagamento', 'Não foi feito'),
    ];
  if (stage === 'expired')
    return [
      ...steps,
      {
        state: 'stop',
        title: 'O prazo para aprovar terminou',
        detail: 'É preciso uma nova análise.',
      },
      wait('Pagamento', 'Não foi feito'),
    ];
  if (stage === 'blocked')
    return [
      ...steps,
      {
        state: 'stop',
        title: 'Compra bloqueada pela regra',
        detail: 'Passa do máximo por compra, do orçamento ou de outra regra do sistema.',
      },
      wait('Pagamento', 'Não foi feito'),
    ];

  steps.push({
    state: 'ok',
    title: record.human_approval === false ? 'Agente comprou sozinho' : 'Você aprovou',
    detail:
      record.human_approval === false
        ? `Dentro do limite automático, ${formatMoment(record.approved_at)}`
        : formatMoment(record.approved_at),
  });
  if (stage === 'paying')
    return [
      ...steps,
      {
        state: 'now',
        title: 'Conferindo o pagamento',
        detail: 'O plano é liberado quando a rede confirmar.',
      },
      delivery,
    ];
  return [
    ...steps,
    {
      state: 'ok',
      title: 'Pagamento confirmado',
      detail: [
        formatMoment(result?.payment.confirmed_at),
        result?.verification &&
          `${formatInteger(result.verification.confirmations)} confirmações da rede`,
      ]
        .filter(Boolean)
        .join(', '),
    },
    {
      state: 'ok',
      title: 'Plano entregue',
      detail: formatMoment(result?.delivery.generated_at),
    },
    {
      state: 'ok',
      title: 'Agente usou o plano',
      detail: 'Aplicou a troca em uma simulação do servidor.',
    },
  ];
}

function Receipt({ result }: { result: PurchaseResult }) {
  const { receipt, payment, verification, audit } = result;
  const hash = receipt.transaction_hash;

  function download() {
    const body = JSON.stringify(
      { simulated_payment: hash === null, ...receipt },
      null,
      2,
    );
    const url = URL.createObjectURL(new Blob([body], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `comprovante-${receipt.order_id}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <>
      <dl className="receipt">
        <div>
          <dt>Valor</dt>
          <dd>{formatUsdc(payment.payment_terms.amount_units)} de teste</dd>
        </div>
        <div>
          <dt>Pedido</dt>
          <dd className="code">{receipt.order_id}</dd>
        </div>
        <div>
          <dt>Transação</dt>
          <dd className={hash ? 'code' : undefined}>
            {hash ?? 'Compra simulada, sem transação na rede'}
          </dd>
        </div>
        {verification && (
          <div>
            <dt>Conferência na rede de teste</dt>
            <dd>
              {formatInteger(verification.confirmations)} confirmações, bloco{' '}
              {formatInteger(verification.block_number)}
            </dd>
          </div>
        )}
      </dl>
      <details>
        <summary>Registro do pagamento</summary>
        <ul className="audit">
          {audit.map((entry) => (
            <li key={entry.event}>
              <span>{AUDIT[entry.event] ?? entry.event}</span>
              <time dateTime={entry.at}>{formatMoment(entry.at)}</time>
            </li>
          ))}
        </ul>
      </details>
      {hash && (
        <a
          className="button secondary"
          href={`https://sepolia.basescan.org/tx/${hash}`}
          target="_blank"
          rel="noreferrer"
        >
          Conferir na rede de teste
        </a>
      )}
      <Button variant="secondary" onClick={download}>
        Baixar comprovante
      </Button>
    </>
  );
}

interface Props {
  record: AnalysisRecord;
  task: Task;
  result?: PurchaseResult | undefined;
}

/** Autorização, pagamento e comprovante de um plano, em uma linha do tempo. */
export function PurchasePanel({ record, task, result }: Props) {
  const { api, apply, analyze } = useWorkspace();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [checks, setChecks] = useState(0);
  const [notSent, setNotSent] = useState(false);
  const [lose, setLose] = useState(
    () => api.simulation?.getLoseNextConfirmation() ?? false,
  );
  const working = useRef(false);
  const { stage } = record;

  const run = useCallback(
    async (operation: () => Promise<PurchaseUpdate>) => {
      // O estado demora a atualizar; a referência impede que um clique duplo aja duas vezes.
      if (working.current) return null;
      working.current = true;
      setBusy(true);
      setNotice('');
      try {
        const update = await operation();
        apply(update);
        setNotice(update.notice ?? '');
        setNotSent(update.notSent ?? false);
        return update;
      } catch {
        setNotice(
          'Sua sessão pode ter terminado. Entre de novo e volte a este servidor.',
        );
        return null;
      } finally {
        working.current = false;
        setBusy(false);
      }
    },
    [apply],
  );

  const check = useCallback(async () => {
    if (await run(() => checkPayment(api, record))) setChecks((n) => n + 1);
  }, [api, record, run]);

  useEffect(() => {
    if (stage !== 'paying' || busy || notSent || checks >= AUTOMATIC_CHECKS) return;
    const timer = setTimeout(() => void check(), checks === 0 ? 1_500 : CHECK_EVERY_MS);
    return () => clearTimeout(timer);
  }, [stage, busy, notSent, checks, check]);

  async function approve() {
    const update = await run(() => approvePurchase(api, record));
    if (update?.record.stage === 'paying')
      await run(() => sendPayment(api, update.record));
  }

  async function analyzeAgain() {
    setBusy(true);
    setNotice('');
    try {
      const fresh = await analyze({
        resource_id: record.resource_id,
        monthly_requests: record.monthly_requests,
        assessment: task.request.assessment,
      });
      void navigate(`/servidor/${fresh.task_id}`);
    } catch {
      setNotice('O agente não conseguiu analisar agora. Tente de novo.');
    } finally {
      setBusy(false);
    }
  }

  const ask = () => void run(() => requestPurchase(api, record));
  const steps = useSteps(record, task, result);
  const price = formatUsdc(record.plan_units ?? 0);

  return (
    <section className="panel purchase" aria-labelledby="purchase-title">
      <h2 id="purchase-title">
        {stage === 'done' ? 'Comprovante' : 'Andamento da compra'}
      </h2>
      <Timeline steps={steps} />
      {notice && <Notice tone="stop">{notice}</Notice>}

      {(stage === 'idle' || stage === 'declined') && (
        <>
          <Button busy={busy} onClick={ask}>
            {busy ? 'Pedindo...' : 'Pedir ao agente para comprar'}
          </Button>
          <p className="hint">
            Se o preço couber no limite automático da empresa, o agente paga na hora. Se
            passar, ele espera a sua aprovação.
          </p>
        </>
      )}

      {stage === 'approval' && (
        <>
          <Button busy={busy} onClick={() => void approve()}>
            Aprovar compra de {price}
          </Button>
          <Button
            variant="secondary"
            disabled={busy}
            onClick={() => apply({ record: { ...record, stage: 'declined' } })}
          >
            Não comprar
          </Button>
          <p className="hint">
            Você compra o passo a passo da troca, e o servidor não é alterado. Sem a sua
            aprovação nada é pago, e o pedido vence sozinho.
          </p>
        </>
      )}

      {api.simulation && ['idle', 'declined', 'approval'].includes(stage) && (
        <label className="check">
          <input
            type="checkbox"
            checked={lose}
            onChange={(e) => {
              setLose(e.target.checked);
              api.simulation?.setLoseNextConfirmation(e.target.checked);
            }}
          />
          Simular que a confirmação do pagamento se perdeu
        </label>
      )}

      {stage === 'blocked' && (
        <>
          <p>Nem uma aprovação ou um pedido na conversa libera esta compra.</p>
          <Link className="button primary" to="/regras">
            Ver regras de compra
          </Link>
          <Button variant="secondary" busy={busy} onClick={ask}>
            Pedir de novo
          </Button>
        </>
      )}

      {stage === 'expired' && (
        <Button busy={busy} onClick={() => void analyzeAgain()}>
          Analisar de novo
        </Button>
      )}

      {stage === 'paying' && !notSent && (
        <>
          {checks > 0 && (
            <Notice>
              A confirmação ainda não chegou. O agente está procurando o pagamento já
              feito e não vai cobrar de novo.
            </Notice>
          )}
          <Button variant="secondary" busy={busy} onClick={() => void check()}>
            {busy ? 'Conferindo...' : 'Conferir agora'}
          </Button>
        </>
      )}
      {stage === 'paying' && notSent && (
        <>
          <Notice>
            A compra foi aprovada, mas o pagamento ainda não saiu. Nada foi cobrado.
          </Notice>
          {record.authorization_id ? (
            <Button busy={busy} onClick={() => void run(() => sendPayment(api, record))}>
              Enviar pagamento aprovado
            </Button>
          ) : (
            <Button busy={busy} onClick={ask}>
              Retomar compra
            </Button>
          )}
        </>
      )}

      {stage === 'done' && result && <Receipt result={result} />}
    </section>
  );
}
