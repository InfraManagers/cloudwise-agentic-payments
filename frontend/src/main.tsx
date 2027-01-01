import '@fontsource-variable/archivo';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { createHttpApi } from './api/http';
import { createSimulatedApi } from './api/simulated';
import { App } from './App';
import { createDemoAuth } from './auth/demo';
import { Logo, Notice } from './components/ui';
import { readConfig } from './config';
import './styles.css';

async function start() {
  const config = readConfig(import.meta.env);
  if (config.source === 'invalid')
    return (
      <div className="splash">
        <Logo />
        <Notice tone="stop">
          Falta configurar: {config.missing.join(', ')}. Veja o arquivo .env.example.
        </Notice>
      </div>
    );
  if (config.source === 'simulated')
    return <App api={createSimulatedApi()} auth={createDemoAuth()} />;

  // Carregado só quando preciso, para a versão simulada não levar o cliente do Cognito.
  const { createCognitoAuth } = await import('./auth/cognito');
  const auth = createCognitoAuth(config.userPoolId, config.clientId);
  return <App api={createHttpApi(config.apiUrl, () => auth.getToken())} auth={auth} />;
}

const root = document.getElementById('root');
if (!root) throw new Error('Elemento #root não encontrado');
void start().then((app) => createRoot(root).render(<StrictMode>{app}</StrictMode>));
