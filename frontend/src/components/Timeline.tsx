import type { ReactNode } from 'react';

export type StepState = 'ok' | 'now' | 'wait' | 'stop';
export interface Step {
  state: StepState;
  title: string;
  detail?: ReactNode;
}

const SPOKEN: Record<StepState, string> = {
  ok: 'Concluído: ',
  now: 'Agora: ',
  wait: 'Ainda não aconteceu: ',
  stop: 'Interrompido: ',
};

function Dot({ state }: { state: StepState }) {
  return (
    <span className="dot" aria-hidden="true">
      {state === 'ok' && (
        <svg width="12" height="12" viewBox="0 0 12 12">
          <path d="M2 6.4l2.6 2.6L10 3.2" />
        </svg>
      )}
      {state === 'stop' && (
        <svg width="12" height="12" viewBox="0 0 12 12">
          <path d="M2.5 2.5l7 7M9.5 2.5l-7 7" />
        </svg>
      )}
    </span>
  );
}

export function Timeline({ steps }: { steps: Step[] }) {
  return (
    <ol className="timeline">
      {steps.map((step) => (
        <li
          key={step.title}
          className={step.state}
          aria-current={step.state === 'now' ? 'step' : undefined}
        >
          <Dot state={step.state} />
          <div>
            <strong>
              <span className="sr-only">{SPOKEN[step.state]}</span>
              {step.title}
            </strong>
            {step.detail && <p>{step.detail}</p>}
          </div>
        </li>
      ))}
    </ol>
  );
}
