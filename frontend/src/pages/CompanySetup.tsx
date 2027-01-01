import { useState, type FormEvent } from 'react';
import { ApiError, type CloudWiseApi } from '../api/client';
import type { Company } from '../api/types';
import { SourceBanner } from '../components/Shell';
import { Button, Field, Logo, Notice, PageTitle } from '../components/ui';

interface Props {
  api: CloudWiseApi;
  onDone(company: Company): void;
  signOut(): void;
}

export function CompanySetup({ api, onDone, signOut }: Props) {
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      onDone(await api.registerCompany(name.trim()));
    } catch (e) {
      // 409: outra aba cadastrou antes, então use aquela empresa.
      const existing =
        e instanceof ApiError && e.status === 409
          ? await api.getCompany().catch(() => null)
          : null;
      if (existing) onDone(existing);
      else {
        setError('Não foi possível cadastrar a empresa agora. Tente de novo.');
        setBusy(false);
      }
    }
  }

  return (
    <div className="setup">
      <SourceBanner simulated={api.simulation !== undefined} />
      <main>
        <Logo />
        <PageTitle title="Cadastre sua empresa">
          Os servidores, as regras e os comprovantes ficam ligados a ela.
        </PageTitle>
        <form className="panel" onSubmit={(e) => void submit(e)}>
          <Field
            label="Nome da empresa"
            hint="Use um nome fictício."
            value={name}
            onChange={(e) => setName(e.target.value)}
            minLength={2}
            maxLength={120}
            autoComplete="off"
            required
          />
          {error && <Notice tone="stop">{error}</Notice>}
          <div className="actions">
            <Button type="submit" busy={busy} disabled={name.trim().length < 2}>
              Cadastrar empresa
            </Button>
            <Button variant="quiet" onClick={signOut}>
              Sair
            </Button>
          </div>
        </form>
      </main>
    </div>
  );
}
