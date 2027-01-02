import { useEffect, useRef, useState, type FormEvent } from 'react';
import type { Task } from '../api/types';
import { useWorkspace } from '../store/workspace';
import { RichText } from './RichText';
import { Button } from './ui';

interface Message {
  id: number;
  from: 'person' | 'agent' | 'error';
  text: string;
  source?: Source;
}
type Source = Task['analysis']['explanation_source'];

const SOURCE: Record<Source, string> = {
  bedrock: 'Agente, com IA',
  deterministic: 'Agente, resposta automática',
};

/**
 * Perguntas sobre uma análise. O agente só explica: aqui não há chamada de
 * compra, então nada digitado pode aprovar, pagar ou mudar uma regra.
 */
export function Chat({ task }: { task: Task }) {
  const { api } = useWorkspace();
  const [messages, setMessages] = useState<Message[]>([
    {
      id: 0,
      from: 'agent',
      text: task.analysis.explanation,
      source: task.analysis.explanation_source,
    },
  ]);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const log = useRef<HTMLDivElement>(null);

  // Leva à mensagem mais nova, mas abre a análise pelo começo.
  useEffect(() => {
    const last = log.current?.querySelector<HTMLElement>('.message:last-of-type');
    if (log.current && last && messages.length > 1)
      log.current.scrollTop = last.offsetTop;
  }, [messages.length]);

  async function send(event: FormEvent) {
    event.preventDefault();
    const question = draft.trim();
    if (!question || busy) return;
    const add = (from: Message['from'], text: string, source?: Source) =>
      setMessages((old) => [
        ...old,
        { id: old.length, from, text, ...(source ? { source } : {}) },
      ]);
    add('person', question);
    setDraft('');
    setBusy(true);
    try {
      const reply = await api.createTask({
        resource_id: task.resource_id,
        assessment: task.request.assessment,
        message: question,
      });
      add('agent', reply.analysis.explanation, reply.analysis.explanation_source);
    } catch {
      add('error', 'O agente não respondeu. Tente de novo em instantes.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel chat" aria-labelledby="chat-title">
      <h2 id="chat-title">Pergunte ao agente</h2>
      <div className="messages" ref={log} role="log" aria-live="polite" tabIndex={0}>
        {messages.map((m) => (
          <div key={m.id} className={`message ${m.from}`}>
            <b>{m.from === 'person' ? 'Você' : m.source ? SOURCE[m.source] : 'Agente'}</b>
            {m.from === 'agent' ? <RichText text={m.text} /> : <p>{m.text}</p>}
          </div>
        ))}
        {busy && <p className="hint">O agente está respondendo...</p>}
      </div>
      <form onSubmit={(e) => void send(e)}>
        <input
          aria-label="Sua pergunta"
          placeholder="Faça uma pergunta"
          maxLength={2000}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
        />
        <Button type="submit" variant="secondary" busy={busy} disabled={!draft.trim()}>
          Perguntar
        </Button>
      </form>
      <p className="hint">
        A conversa só explica. Compras e regras mudam apenas nos botões da tela.
      </p>
    </section>
  );
}
