export type AuthStep = 'done' | 'confirm-code' | 'new-password' | 'forgot';

export interface AuthClient {
  /** "demo" abre sem credenciais; "password" é uma conta real do Cognito. */
  readonly kind: 'demo' | 'password';
  isSignedIn(): Promise<boolean>;
  signIn(email: string, password: string): Promise<AuthStep>;
  signUp(email: string, password: string): Promise<AuthStep>;
  confirmCode(email: string, code: string): Promise<void>;
  setNewPassword(password: string): Promise<AuthStep>;
  /** Envia um código por e-mail. Não revela se a conta existe. */
  requestReset(email: string): Promise<void>;
  confirmReset(email: string, code: string, password: string): Promise<void>;
  signOut(): Promise<void>;
  getToken(): Promise<string>;
}

/** Mensagem já escrita para a pessoa. */
export class AuthError extends Error {}
