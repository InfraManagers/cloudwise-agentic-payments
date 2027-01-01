import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { createSimulatedApi } from '../api/simulated';
import { App } from '../App';
import { createDemoAuth } from '../auth/demo';

const company = {
  company_id: 'company-123',
  owner_user_id: 'user-456',
  name: 'Empresa Alpha',
  created_at: '2027-01-01T12:00:00Z',
};

async function openRules(simulated: boolean) {
  window.location.hash = '#/regras';
  const auth = createDemoAuth();
  await auth.signIn('', '');
  const { simulation, ...api } = createSimulatedApi(0);
  const source = { ...api, getCompany: async () => company };
  render(
    <App
      api={simulated && simulation ? { ...source, simulation } : source}
      auth={auth}
    />,
  );
  await screen.findByRole('heading', { name: 'Regras de compra' });
}

it('mostra e copia os códigos da empresa no sistema real', async () => {
  const user = userEvent.setup();
  await openRules(false);
  expect(screen.getByText('company-123')).toBeVisible();
  expect(screen.getByText('user-456')).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Copiar os códigos' }));
  expect(await screen.findByText('Códigos copiados.')).toBeVisible();
  expect(await navigator.clipboard.readText()).toBe(
    'company_id: company-123\nowner_user_id: user-456',
  );
});

it('não pede os códigos na demonstração', async () => {
  await openRules(true);
  expect(screen.queryByText('Códigos para liberar as compras')).not.toBeInTheDocument();
});
