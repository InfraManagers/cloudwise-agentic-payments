import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import type { CloudWiseApi } from '../api/client';
import { createSimulatedApi } from '../api/simulated';
import { App } from '../App';
import { createDemoAuth } from '../auth/demo';
import { RichText } from '../components/RichText';

it('mostra a formatação da resposta da IA sem aceitar HTML', () => {
  const { container } = render(
    <RichText
      text={[
        '## Análise',
        '**Motivo:** cabe <i>bem</i>',
        '---',
        '| Oferta | Custo |',
        '|---|---|',
        '| **ec2-16** | R$ 720 |',
        '',
        '1. Validar',
        '',
        '2. Trocar',
        '- item',
      ].join('\n')}
    />,
  );
  expect(screen.getByRole('heading', { name: 'Análise' })).toBeVisible();
  expect(screen.getByRole('cell', { name: 'ec2-16' })).toBeVisible();
  expect(screen.getAllByRole('row')).toHaveLength(2);
  expect(screen.getAllByRole('listitem')).toHaveLength(3);
  expect(container.querySelector('i')).toBeNull();
  expect(container).toHaveTextContent('cabe <i>bem</i>');
  expect(container).not.toHaveTextContent(/\*\*|##|---/);
});

/** Como o Seller responde quando as ofertas ainda não estão à venda. */
function withoutOffers(): CloudWiseApi {
  const api = createSimulatedApi(0);
  return {
    ...api,
    async createTask(input) {
      const task = await api.createTask(input);
      const { decision } = task.analysis;
      return {
        ...task,
        analysis: {
          ...task.analysis,
          decision: {
            ...decision,
            action: 'maintain',
            recommended_offer_id: null,
            recommended_offer_version: null,
            monthly_savings_brl_cents: 0,
            annual_savings_brl_cents: 0,
            evaluations: decision.evaluations.map((e) => ({ ...e, available: false })),
          },
        },
      };
    },
  };
}

it('explica quando a opção mais barata está fora do catálogo', async () => {
  const user = userEvent.setup();
  window.location.hash = '';
  render(<App api={withoutOffers()} auth={createDemoAuth()} />);
  await user.click(await screen.findByRole('button', { name: 'Abrir a demonstração' }));
  await user.type(await screen.findByLabelText('Nome da empresa'), 'Empresa Alpha');
  await user.click(screen.getByRole('button', { name: 'Cadastrar empresa' }));
  await user.click(
    await screen.findByRole('button', { name: 'Usar 4 servidores de exemplo' }),
  );
  const card = async (name: string) =>
    (await screen.findByText(name)).closest('li') as HTMLElement;
  expect(await card('web-01')).toHaveTextContent('fora do catálogo agora');
  expect(await card('blog-04')).toHaveTextContent('Já está no tamanho certo');
  await user.click(within(await card('web-01')).getByRole('link'));
  expect(await screen.findByText(/Uma opção de 16 GB serviria/)).toBeVisible();
});
