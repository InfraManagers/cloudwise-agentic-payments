import { readJson, removeKey, writeJson } from '../store/storage';
import type { AuthClient } from './auth';

const KEY = 'cloudwise.demo-session';

/** Abre a fonte simulada. Não é um login e não pede segredo. */
export function createDemoAuth(): AuthClient {
  const open = async () => {
    writeJson(KEY, true);
    return 'done' as const;
  };
  return {
    kind: 'demo',
    isSignedIn: async () => readJson(KEY, false),
    signIn: open,
    signUp: open,
    setNewPassword: open,
    confirmCode: async () => undefined,
    requestReset: async () => undefined,
    confirmReset: async () => undefined,
    signOut: async () => removeKey(KEY),
    getToken: async () => '',
  };
}
