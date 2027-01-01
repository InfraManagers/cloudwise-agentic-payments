import { useCallback, useEffect, useState } from 'react';
import { HashRouter, Navigate, Route, Routes } from 'react-router-dom';
import type { CloudWiseApi } from './api/client';
import type { Company } from './api/types';
import type { AuthClient } from './auth/auth';
import { Shell } from './components/Shell';
import { Button, Logo, Notice } from './components/ui';
import { AddServer } from './pages/AddServer';
import { CompanySetup } from './pages/CompanySetup';
import { History } from './pages/History';
import { Login } from './pages/Login';
import { Recommendations } from './pages/Recommendations';
import { Results } from './pages/Results';
import { Rules } from './pages/Rules';
import { ServerDetail } from './pages/ServerDetail';
import { WorkspaceProvider } from './store/workspace';

type Session =
  | { at: 'loading' }
  | { at: 'signed-out' }
  | { at: 'no-company' }
  | { at: 'error' }
  | { at: 'ready'; company: Company };

export function App({ api, auth }: { api: CloudWiseApi; auth: AuthClient }) {
  const [session, setSession] = useState<Session>({ at: 'loading' });

  const open = useCallback(async () => {
    if (!(await auth.isSignedIn())) return setSession({ at: 'signed-out' });
    try {
      const company = await api.getCompany();
      setSession(company ? { at: 'ready', company } : { at: 'no-company' });
    } catch {
      setSession({ at: 'error' });
    }
  }, [api, auth]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- o estado só muda depois da espera
    void open();
  }, [open]);

  const signOut = useCallback(() => {
    void auth
      .signOut()
      .catch(() => undefined)
      .then(() => setSession({ at: 'signed-out' }));
  }, [auth]);

  if (session.at === 'loading')
    return (
      <p className="splash" role="status">
        Abrindo o CloudWise...
      </p>
    );
  if (session.at === 'signed-out')
    return <Login auth={auth} onDone={() => void open()} />;
  if (session.at === 'error')
    return (
      <div className="splash">
        <Logo />
        <Notice tone="stop">O serviço do CloudWise não respondeu.</Notice>
        <div className="actions">
          <Button onClick={() => void open()}>Tentar de novo</Button>
          <Button variant="quiet" onClick={signOut}>
            Sair
          </Button>
        </div>
      </div>
    );
  if (session.at === 'no-company')
    return (
      <CompanySetup
        api={api}
        signOut={signOut}
        onDone={(company) => setSession({ at: 'ready', company })}
      />
    );

  return (
    <WorkspaceProvider
      key={session.company.company_id}
      api={api}
      company={session.company}
      signOut={signOut}
    >
      <HashRouter>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Recommendations />} />
            <Route path="adicionar" element={<AddServer />} />
            <Route path="servidor/:taskId" element={<ServerDetail />} />
            <Route path="historico" element={<History />} />
            <Route path="resultados" element={<Results />} />
            <Route path="regras" element={<Rules />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </HashRouter>
    </WorkspaceProvider>
  );
}
