import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { createSimulatedApi } from '../api/simulated';
import { App } from '../App';
import { createDemoAuth } from '../auth/demo';

it('vai da entrada até o comprovante', async () => {
  const user = userEvent.setup();
  window.location.hash = '';
  render(<App api={createSimulatedApi(0)} auth={createDemoAuth()} />);

  await user.click(await screen.findByRole('button', { name: 'Abrir a demonstração' }));
  await user.type(await screen.findByLabelText('Nome da empresa'), 'Empresa Alpha');
  await user.click(screen.getByRole('button', { name: 'Cadastrar empresa' }));
  await user.click(
    await screen.findByRole('button', { name: 'Usar 4 servidores de exemplo' }),
  );
  expect(await screen.findByText('Em 3 de 4 servidores analisados.')).toBeVisible();

  const [first] = within(screen.getByRole('main')).getAllByRole('listitem');
  expect(first).toHaveTextContent('web-01');
  await user.click(within(first as HTMLElement).getByRole('link'));
  await user.click(
    await screen.findByRole('button', { name: 'Pedir ao agente para comprar' }),
  );
  await user.click(
    await screen.findByRole('button', { name: /Aprovar compra de 1,00\s*USDC/ }),
  );
  expect(
    await screen.findByText(
      'Compra simulada, sem transação na rede',
      {},
      { timeout: 4000 },
    ),
  ).toBeVisible();

  expect(screen.getByText('O agente usou o plano no web-01')).toBeVisible();

  await user.click(screen.getByRole('link', { name: 'Resultados' }));
  expect(await screen.findByText(/Redução de 20%/)).toBeVisible();
});
