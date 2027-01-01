import { useId, type ComponentProps, type ReactNode } from 'react';
import type { Tone } from '../domain/server';

export function Logo() {
  return (
    <span className="logo">
      <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
        <rect x="2" y="14" width="6" height="10" rx="1" fill="currentColor" />
        <rect x="10" y="8" width="6" height="16" rx="1" fill="currentColor" />
        <rect
          x="18.8"
          y="2.8"
          width="4.6"
          height="20.4"
          rx="1"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeDasharray="2.6 2.2"
        />
      </svg>
      CloudWise
    </span>
  );
}

interface ButtonProps extends ComponentProps<'button'> {
  variant?: 'primary' | 'secondary' | 'quiet';
  busy?: boolean;
}

export function Button({
  variant = 'primary',
  busy = false,
  className = '',
  children,
  disabled,
  ...rest
}: ButtonProps) {
  return (
    <button
      type="button"
      {...rest}
      disabled={disabled || busy}
      aria-busy={busy}
      className={`button ${variant} ${className}`}
    >
      {children}
    </button>
  );
}

interface FieldProps extends Omit<ComponentProps<'input'>, 'id'> {
  label: string;
  hint?: string;
  error?: string | undefined;
  suffix?: string;
}

export function Field({ label, hint, error, suffix, ...input }: FieldProps) {
  const id = useId();
  const described = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean);
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <span className="input">
        <input
          {...input}
          id={id}
          aria-invalid={error ? true : undefined}
          aria-describedby={described.length ? described.join(' ') : undefined}
        />
        {suffix && <span aria-hidden="true">{suffix}</span>}
      </span>
      {error && (
        <p className="field-error" id={`${id}-error`}>
          {error}
        </p>
      )}
      {hint && (
        <p className="hint" id={`${id}-hint`}>
          {hint}
        </p>
      )}
    </div>
  );
}

export const Tag = ({ tone, children }: { tone: Tone; children: ReactNode }) => (
  <span className={`tag ${tone}`}>{children}</span>
);

export const Notice = ({
  tone = 'warn',
  children,
}: {
  tone?: 'warn' | 'stop' | 'neutral';
  children: ReactNode;
}) => (
  <div className={`notice ${tone}`} role="status">
    {children}
  </div>
);

export const Figure = ({
  label,
  value,
  good = false,
}: {
  label: string;
  value: string;
  good?: boolean;
}) => (
  <div className="figure">
    <dt>{label}</dt>
    <dd className={good ? 'good' : undefined}>{value}</dd>
  </div>
);

export const PageTitle = ({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) => (
  <header className="page-title">
    <h1>{title}</h1>
    {children && <p>{children}</p>}
  </header>
);
