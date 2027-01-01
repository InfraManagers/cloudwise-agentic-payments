export type AppConfig =
  | { source: 'simulated' }
  | { source: 'buyer'; apiUrl: string; userPoolId: string; clientId: string }
  | { source: 'invalid'; missing: string[] };

type Env = Record<string, unknown>;

/**
 * A fonte simulada nunca entra em silêncio: pedir "buyer" com
 * configurações faltando é um erro que a pessoa vê.
 */
export function readConfig(env: Env): AppConfig {
  const text = (name: string) => {
    const value = env[name];
    return typeof value === 'string' ? value.trim() : '';
  };
  const source = text('VITE_DATA_SOURCE') || 'simulated';
  if (source === 'simulated') return { source };
  if (source !== 'buyer') return { source: 'invalid', missing: ['VITE_DATA_SOURCE'] };

  const names = [
    'VITE_BUYER_API_URL',
    'VITE_COGNITO_USER_POOL_ID',
    'VITE_COGNITO_CLIENT_ID',
  ];
  const missing = names.filter((name) => !text(name));
  if (missing.length > 0) return { source: 'invalid', missing };
  return {
    source,
    apiUrl: text('VITE_BUYER_API_URL'),
    userPoolId: text('VITE_COGNITO_USER_POOL_ID'),
    clientId: text('VITE_COGNITO_CLIENT_ID'),
  };
}
