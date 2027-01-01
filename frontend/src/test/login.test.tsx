import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { AuthError, type AuthClient } from '../auth/auth';
import { Login } from '../pages/Login';

const client = (methods: Partial<AuthClient>): AuthClient => ({
  kind: 'password',
  isSignedIn: async () => false,
  signIn: async () => 'done',
  signUp: async () => 'confirm-code',
  confirmCode: async () => undefined,
  setNewPassword: async () => 'done',
  requestReset: async () => undefined,
  confirmReset: async () => undefined,
  signOut: async () => undefined,
  getToken: async () => '',
  ...methods,
});

it('cria a conta, confirma o código e entra', async () => {
  const user = userEvent.setup();
  const confirmCode = vi.fn().mockResolvedValue(undefined);
  const onDone = vi.fn();
  render(<Login auth={client({ confirmCode })} onDone={onDone} />);

  await user.click(screen.getByRole('button', { name: 'Criar conta' }));
  await user.type(screen.getByLabelText('E-mail'), 'pessoa@example.com');
  await user.type(screen.getByLabelText('Senha'), 'placeholder-value');
  await user.click(screen.getByRole('button', { name: 'Criar conta' }));
  await user.type(await screen.findByLabelText('Código'), '123456');
  await user.click(screen.getByRole('button', { name: 'Confirmar código' }));

  expect(confirmCode).toHaveBeenCalledWith('pessoa@example.com', '123456');
  expect(onDone).toHaveBeenCalledOnce();
});

it('mostra por que a entrada falhou', async () => {
  const user = userEvent.setup();
  const signIn = vi.fn().mockRejectedValue(new AuthError('E-mail ou senha incorretos.'));
  render(<Login auth={client({ signIn })} onDone={vi.fn()} />);
  await user.type(screen.getByLabelText('E-mail'), 'pessoa@example.com');
  await user.type(screen.getByLabelText('Senha'), 'placeholder-value');
  await user.click(screen.getByRole('button', { name: 'Entrar' }));
  expect(await screen.findByText('E-mail ou senha incorretos.')).toBeVisible();
});

it('troca a senha esquecida e entra', async () => {
  const user = userEvent.setup();
  const confirmReset = vi.fn().mockResolvedValue(undefined);
  const onDone = vi.fn();
  render(<Login auth={client({ confirmReset })} onDone={onDone} />);
  await user.click(screen.getByRole('button', { name: 'Esqueci a senha' }));
  await user.type(screen.getByLabelText('E-mail'), 'pessoa@example.com');
  await user.click(screen.getByRole('button', { name: 'Enviar código' }));
  await user.type(await screen.findByLabelText('Código'), '123456');
  await user.type(screen.getByLabelText('Nova senha'), 'placeholder-value');
  await user.click(screen.getByRole('button', { name: 'Salvar senha e entrar' }));
  expect(confirmReset).toHaveBeenCalledWith(
    'pessoa@example.com',
    '123456',
    'placeholder-value',
  );
  expect(onDone).toHaveBeenCalledOnce();
});
