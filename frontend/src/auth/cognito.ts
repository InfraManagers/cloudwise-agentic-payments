import { Amplify } from 'aws-amplify';
import {
  confirmResetPassword,
  confirmSignIn,
  confirmSignUp,
  fetchAuthSession,
  resetPassword,
  signIn,
  signOut,
  signUp,
} from 'aws-amplify/auth';
import { cognitoUserPoolsTokenProvider } from 'aws-amplify/auth/cognito';
import { sessionStorage } from 'aws-amplify/utils';
import { AuthError, type AuthClient, type AuthStep } from './auth';

const MESSAGES: Record<string, string> = {
  NotAuthorizedException: 'E-mail ou senha incorretos.',
  UserNotFoundException: 'E-mail ou senha incorretos.',
  UsernameExistsException: 'Já existe uma conta com este e-mail. Tente entrar.',
  InvalidPasswordException:
    'A senha precisa ter 12 caracteres ou mais, com letra maiúscula, minúscula, número e símbolo.',
  CodeMismatchException: 'Código incorreto. Confira o e-mail e tente de novo.',
  ExpiredCodeException: 'Este código venceu. Peça outro.',
  LimitExceededException: 'Muitas tentativas. Espere alguns minutos.',
  TooManyRequestsException: 'Muitas tentativas. Espere alguns minutos.',
};

async function translated<T>(operation: () => Promise<T>): Promise<T> {
  try {
    return await operation();
  } catch (error) {
    if (error instanceof AuthError) throw error;
    const name = error instanceof Error ? error.name : '';
    throw new AuthError(
      MESSAGES[name] ?? 'Não foi possível falar com o serviço de login. Tente de novo.',
    );
  }
}

function toStep(step: string): AuthStep {
  if (step === 'DONE') return 'done';
  if (step === 'CONFIRM_SIGN_UP') return 'confirm-code';
  if (step === 'CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED') return 'new-password';
  if (step === 'RESET_PASSWORD') return 'forgot';
  throw new AuthError('Esta conta pede uma etapa de login que a tela ainda não oferece.');
}

/** Cognito com SRP: a senha nunca trafega pela rede. */
export function createCognitoAuth(
  userPoolId: string,
  userPoolClientId: string,
): AuthClient {
  Amplify.configure({ Auth: { Cognito: { userPoolId, userPoolClientId } } });
  // O acesso termina junto com a aba do navegador.
  cognitoUserPoolsTokenProvider.setKeyValueStorage(sessionStorage);

  const token = async () =>
    (await fetchAuthSession()).tokens?.accessToken.toString() ?? null;

  return {
    kind: 'password',
    async isSignedIn() {
      return (await token().catch(() => null)) !== null;
    },
    signIn: (username, password) =>
      translated(async () =>
        toStep((await signIn({ username, password })).nextStep.signInStep),
      ),
    signUp: (username, password) =>
      translated(async () => {
        const { nextStep } = await signUp({
          username,
          password,
          options: { userAttributes: { email: username } },
        });
        return nextStep.signUpStep === 'DONE' ? 'done' : 'confirm-code';
      }),
    confirmCode: (username, confirmationCode) =>
      translated(async () => {
        await confirmSignUp({ username, confirmationCode });
      }),
    setNewPassword: (challengeResponse) =>
      translated(async () =>
        toStep((await confirmSignIn({ challengeResponse })).nextStep.signInStep),
      ),
    requestReset: (username) =>
      translated(async () => {
        await resetPassword({ username });
      }),
    confirmReset: (username, confirmationCode, newPassword) =>
      translated(() => confirmResetPassword({ username, confirmationCode, newPassword })),
    signOut: () => signOut(),
    async getToken() {
      const value = await token().catch(() => null);
      if (!value) throw new AuthError('Sua sessão terminou. Entre de novo.');
      return value;
    },
  };
}
