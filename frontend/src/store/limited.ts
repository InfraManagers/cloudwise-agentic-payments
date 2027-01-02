const AT_ONCE = 2;
const RETRY_AFTER_MS = 800;

/**
 * Lê vários registros sem sobrecarregar o backend, que atende poucos pedidos
 * ao mesmo tempo. Cada leitura que falha é repetida uma vez. Só para leituras.
 */
export async function readAll<T, R>(
  items: T[],
  read: (item: T) => Promise<R>,
  active: () => boolean,
  retryAfterMs = RETRY_AFTER_MS,
): Promise<R[]> {
  const found: (R | undefined)[] = [];
  let next = 0;
  async function worker() {
    while (next < items.length && active()) {
      const at = next++;
      const item = items[at] as T;
      try {
        found[at] = await read(item);
      } catch {
        await new Promise((resolve) => setTimeout(resolve, retryAfterMs));
        if (!active()) return;
        found[at] = await read(item).catch(() => undefined);
      }
    }
  }
  await Promise.all(Array.from({ length: AT_ONCE }, worker));
  return found.filter((value) => value !== undefined);
}
