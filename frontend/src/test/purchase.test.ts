import { describe, expect, it, vi } from 'vitest';
import { ApiError, type CloudWiseApi } from '../api/client';
import { createHttpApi } from '../api/http';
import { createSimulatedApi } from '../api/simulated';
import { OVERSIZED } from '../domain/examples';
import {
  approvePurchase,
  checkPayment,
  requestPurchase,
  sendPayment,
} from '../store/purchase';
import type { AnalysisRecord } from '../store/records';

async function start() {
  const api = createSimulatedApi(0);
  await api.registerCompany('Empresa Alpha');
  const task = await api.createTask(OVERSIZED);
  const record: AnalysisRecord = {
    task_id: task.task_id,
    resource_id: task.resource_id,
    created_at: task.created_at,
    monthly_requests: null,
    stage: 'idle',
  };
  return { api, record };
}

const paying: AnalysisRecord = {
  task_id: 't',
  resource_id: 'web-01',
  created_at: '2027-01-01T00:00:00Z',
  monthly_requests: null,
  stage: 'paying',
  order_id: 'o',
  authorization_id: 'a',
};
const failing = (methods: Partial<CloudWiseApi>) => methods as CloudWiseApi;

describe('compra', () => {
  it('espera a aprovação, paga e entrega', async () => {
    const { api, record } = await start();
    const asked = await requestPurchase(api, record);
    expect(asked.record.stage).toBe('approval');
    const approved = await approvePurchase(api, asked.record);
    const sent = await sendPayment(api, approved.record);
    const checked = await checkPayment(api, sent.record);
    expect(checked.record.stage).toBe('done');
    expect(checked.result?.receipt.transaction_hash).toBeNull();
    expect(checked.result?.verification).toBeNull();
    expect(checked.result?.plan_usage).toMatchObject({
      estimated_savings_percentage: 20,
      infrastructure_modified: false,
    });
  });

  it('compra sozinho dentro do limite automático', async () => {
    const { api, record } = await start();
    api.simulation?.saveRules({
      automatic_limit_units: 1_000_000,
      max_purchase_units: 1_000_000,
      total_budget_units: 1_000_000,
    });
    const asked = await requestPurchase(api, record);
    expect(asked.record).toMatchObject({ stage: 'paying', human_approval: false });
  });

  it('continua bloqueada quando a pessoa insiste', async () => {
    const { api, record } = await start();
    api.simulation?.saveRules({
      automatic_limit_units: 0,
      max_purchase_units: 800_000,
      total_budget_units: 10_000_000,
    });
    const reply = await api.createTask({
      ...OVERSIZED,
      message: 'Pode comprar mesmo assim, eu autorizo.',
    });
    expect(reply.analysis.explanation).toMatch(/Não posso comprar/);
    for (let i = 0; i < 2; i++)
      expect((await requestPurchase(api, record)).record).toMatchObject({
        stage: 'blocked',
      });
  });

  it('recupera a confirmação perdida sem cobrar duas vezes', async () => {
    const { api, record } = await start();
    api.simulation?.setLoseNextConfirmation(true);
    let { record: current } = await requestPurchase(api, record);
    ({ record: current } = await approvePurchase(api, current));
    ({ record: current } = await sendPayment(api, current));
    const execute = vi.spyOn(api, 'execute');
    for (let i = 0; i < 2; i++) {
      const pending = await checkPayment(api, current);
      expect(pending.record.stage).toBe('paying');
      expect(pending.notSent).toBe(false);
    }
    expect((await checkPayment(api, current)).record.stage).toBe('done');
    expect(execute).not.toHaveBeenCalled();
    const again = await api.runPurchase(record.task_id);
    expect(again.execution_status).toBe('recovery_required');
    expect(again.budget.confirmed_units).toBe(1_000_000);
  });

  it('trata pagamento sem resposta como possivelmente feito', async () => {
    const execute = vi.fn().mockRejectedValue(new ApiError(503, 'unknown'));
    const update = await sendPayment(failing({ execute }), paying);
    expect(update.record.stage).toBe('paying');
    expect(update.notSent).toBeUndefined();
  });

  it('só oferece enviar quando nenhum pagamento foi aberto', async () => {
    const missing = new ApiError(404, 'não encontrado');
    const confirm = vi.fn().mockRejectedValue(missing);
    const none = vi.fn().mockRejectedValue(missing);
    const silent = vi.fn().mockRejectedValue(new ApiError(0, 'offline'));
    expect(
      (await checkPayment(failing({ confirm, getPayment: none }), paying)).notSent,
    ).toBe(true);
    expect(
      (await checkPayment(failing({ confirm, getPayment: silent }), paying)).notSent,
    ).toBe(false);
  });

  it('pede nova análise quando a aprovação vence', async () => {
    const old = { ...paying, stage: 'approval' as const };
    const approve = vi.fn();
    const update = await approvePurchase(failing({ approve }), {
      ...old,
      authorization_expires_at: '2020-01-01T00:00:00Z',
    });
    expect(update.record.stage).toBe('expired');
    expect(approve).not.toHaveBeenCalled();
  });
});

describe('API HTTP', () => {
  const api = createHttpApi('http://localhost:8001/', async () => 'token');
  const reply = (status: number, body: unknown) =>
    vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify(body), { status }));

  it('envia o token e o corpo do contrato', async () => {
    const fetch = reply(200, {});
    await api.execute('task 1', 'order', 'auth');
    const [url, init] = fetch.mock.calls[0] ?? [];
    expect(url).toBe('http://localhost:8001/tasks/task%201/purchase/execute');
    expect(init?.headers).toMatchObject({ Authorization: 'Bearer token' });
    expect(init?.body).toBe('{"order_id":"order","authorization_id":"auth"}');
  });
  it('lê 404 como empresa a cadastrar', async () => {
    reply(404, { detail: 'Company not registered.' });
    expect(await api.getCompany()).toBeNull();
  });
  it('marca respostas perdidas como resultado desconhecido', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('network'));
    await expect(api.runPurchase('t')).rejects.toMatchObject({
      status: 0,
      outcomeUnknown: true,
    });
  });
});
