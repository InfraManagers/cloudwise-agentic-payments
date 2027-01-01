import { ApiError, type CloudWiseApi } from './client';
import type { Company } from './types';

const TIMEOUT_MS = 120_000;

export function createHttpApi(
  baseUrl: string,
  getToken: () => Promise<string>,
): CloudWiseApi {
  const root = baseUrl.replace(/\/+$/, '');

  async function request<T>(
    method: 'GET' | 'POST',
    path: string,
    body?: unknown,
  ): Promise<T> {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${await getToken()}`,
    };
    if (body !== undefined) headers['Content-Type'] = 'application/json';

    let response: Response;
    try {
      response = await fetch(root + path, {
        method,
        headers,
        body: body === undefined ? null : JSON.stringify(body),
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
    } catch {
      throw new ApiError(0, 'A API do Buyer não respondeu.');
    }

    if (!response.ok) {
      const payload: unknown = await response.json().catch(() => null);
      const detail =
        payload && typeof payload === 'object' && 'detail' in payload
          ? payload.detail
          : null;
      throw new ApiError(
        response.status,
        typeof detail === 'string' ? detail : `HTTP ${response.status}`,
      );
    }

    try {
      return (await response.json()) as T;
    } catch {
      // O servidor executou, mas a resposta não pôde ser lida.
      throw new ApiError(0, 'A resposta da API do Buyer não pôde ser lida.');
    }
  }

  const purchase = (taskId: string) => `/tasks/${encodeURIComponent(taskId)}/purchase`;
  const order = (taskId: string, orderId: string) =>
    `${purchase(taskId)}/${encodeURIComponent(orderId)}`;

  return {
    async getCompany() {
      try {
        return await request<Company>('GET', '/company');
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }
    },
    registerCompany: (name) => request('POST', '/company', { name }),
    createTask: (input) => request('POST', '/tasks', input),
    getTask: (taskId) => request('GET', `/tasks/${encodeURIComponent(taskId)}`),
    runPurchase: (taskId) => request('POST', `${purchase(taskId)}/run`),
    approve: (taskId, orderId, authorizationId) =>
      request('POST', `${purchase(taskId)}/approve`, {
        order_id: orderId,
        authorization_id: authorizationId,
      }),
    execute: (taskId, orderId, authorizationId) =>
      request('POST', `${purchase(taskId)}/execute`, {
        order_id: orderId,
        authorization_id: authorizationId,
      }),
    getPayment: (taskId, orderId) => request('GET', `${order(taskId, orderId)}/status`),
    confirm: (taskId, orderId) =>
      request('POST', `${purchase(taskId)}/confirm`, { order_id: orderId }),
    getResult: (taskId, orderId) => request('GET', `${order(taskId, orderId)}/result`),
  };
}
