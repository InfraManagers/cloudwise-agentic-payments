import { useState, type FormEvent } from 'react';
import { AuthError, type AuthClient, type AuthStep } from '../auth/auth';
import { Timeline } from '../components/Timeline';
import { Button, Field, Logo, Notice } from '../components/ui';

type Mode = 'sign-in' | 'sign-up' | 'reset' | AuthStepForm;
type AuthStepForm = Exclude<AuthStep, 'done'>;

const SUBMIT: Record<Mode, string> = {
  'sign-in': 'Entrar',
  'sign-up': 'Criar conta',
  'confirm-code': 'Confirmar código',
  'new-password': 'Salvar senha e entrar',
  forgot: 'Enviar código',
  reset: 'Salvar senha e entrar',
};

export function Login({ auth, onDone }: { auth: AuthClient; onDone(): void }) {
  const [mode, setMode] = useState<Mode>('sign-in');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  function go(next: Mode) {
    setError('');
    setPassword('');
    setCode('');
    setMode(next);
  }

  async function attempt(operation: () => Promise<AuthStep | 'reset'>) {
    setBusy(true);
    setError('');
    try {
      const step = await operation();
      if (step === 'done') {
        onDone();
        return;
      }
      if (step !== 'confirm-code') setPassword('');
      setMode(step);
    } catch (e) {
      setError(
        e instanceof AuthError ? e.message : 'Não foi possível entrar. Tente de novo.',
      );
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const user = email.trim();
    void attempt(async () => {
      if (mode === 'sign-up') {
        const step = await auth.signUp(user, password);
        return step === 'done' ? auth.signIn(user, password) : step;
      }
      if (mode === 'confirm-code') {
        await auth.confirmCode(user, code.trim());
        return auth.signIn(user, password);
      }
      if (mode === 'forgot') {
        await auth.requestReset(user);
        return 'reset';
      }
      if (mode === 'reset') {
        await auth.confirmReset(user, code.trim(), password);
        return auth.signIn(user, password);
      }
      if (mode === 'new-password') return auth.setNewPassword(password);
      return auth.signIn(user, password);
    });
  }

  const creating = ['sign-up', 'new-password', 'reset'].includes(mode);
  const asksEmail = ['sign-in', 'sign-up', 'forgot'].includes(mode);
  const asksCode = mode === 'confirm-code' || mode === 'reset';
  const first = mode === 'sign-in' || mode === 'sign-up';

  return (
    <div className="login">
      <main>
        <Logo />
        <h1>Veja quanto sua empresa pode economizar em servidores</h1>
        <p className="lead">
          O agente encontra o que está sobrando e compra o plano de troca, sempre dentro
          das suas regras.
        </p>
        {error && <Notice tone="stop">{error}</Notice>}

        {auth.kind === 'demo' ? (
          <>
            <Button busy={busy} onClick={() => void attempt(() => auth.signIn('', ''))}>
              Abrir a demonstração
            </Button>
            <p className="hint">
              Não precisa de conta. Tudo fica neste navegador, com dados fictícios.
            </p>
          </>
        ) : (
          <form onSubmit={submit}>
            {mode === 'forgot' && (
              <p>
                Informe o e-mail da conta. Enviaremos um código para criar outra senha.
              </p>
            )}
            {asksCode && (
              <>
                <p>
                  {mode === 'reset'
                    ? `Se houver uma conta com ${email.trim()}, o código chega por e-mail.`
                    : `Enviamos um código para ${email.trim()}.`}
                </p>
                <Field
                  label="Código"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  required
                />
              </>
            )}
            {asksEmail && (
              <Field
                label="E-mail"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="username"
                required
              />
            )}
            {mode !== 'confirm-code' && mode !== 'forgot' && (
              <Field
                label={
                  mode === 'new-password' || mode === 'reset' ? 'Nova senha' : 'Senha'
                }
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete={creating ? 'new-password' : 'current-password'}
                minLength={creating ? 12 : undefined}
                {...(creating
                  ? {
                      hint: '12 caracteres ou mais, com letra maiúscula, minúscula, número e símbolo.',
                    }
                  : {})}
                required
              />
            )}
            <Button type="submit" busy={busy}>
              {SUBMIT[mode]}
            </Button>
            {first ? (
              <Button
                variant="secondary"
                onClick={() => go(mode === 'sign-in' ? 'sign-up' : 'sign-in')}
              >
                {mode === 'sign-in' ? 'Criar conta' : 'Já tenho conta'}
              </Button>
            ) : (
              <Button variant="quiet" onClick={() => go('sign-in')}>
                Voltar para entrar
              </Button>
            )}
            {mode === 'sign-in' && (
              <Button variant="quiet" onClick={() => go('forgot')}>
                Esqueci a senha
              </Button>
            )}
          </form>
        )}
      </main>
      <aside aria-label="Exemplo com dados fictícios">
        <div className="sample">
          <p>Economia possível por mês</p>
          <strong>R$ 440</strong>
          <Timeline
            steps={[
              {
                state: 'ok',
                title: 'Agente encontrou uma troca',
                detail: 'Servidor web-01, de 32 GB para 16 GB',
              },
              {
                state: 'ok',
                title: 'Você aprovou',
                detail: 'Plano de 1,00 USDC de teste',
              },
              {
                state: 'now',
                title: 'Pagamento em andamento',
                detail: 'Conferindo na rede de teste',
              },
              {
                state: 'wait',
                title: 'Plano entregue',
                detail: 'Passo a passo da troca',
              },
            ]}
          />
          <p className="hint">Exemplo com dados fictícios.</p>
        </div>
      </aside>
    </div>
  );
}
