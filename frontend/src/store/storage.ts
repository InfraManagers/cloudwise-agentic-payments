/** localStorage que continua funcionando, em memória, quando o navegador o bloqueia. */
const memory = new Map<string, string>();
const PREFIX = 'cloudwise.';

export function readJson<T>(key: string, fallback: T): T {
  let raw = memory.get(key) ?? null;
  try {
    raw ??= window.localStorage.getItem(key);
  } catch {
    // Armazenamento bloqueado: a memória guarda o que foi escrito.
  }
  if (raw === null) return fallback;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

export function writeJson(key: string, value: unknown): void {
  const raw = JSON.stringify(value);
  try {
    window.localStorage.setItem(key, raw);
    memory.delete(key);
  } catch {
    memory.set(key, raw);
  }
}

export function removeKey(key: string): void {
  memory.delete(key);
  try {
    window.localStorage.removeItem(key);
  } catch {
    // Nada para remover.
  }
}

/** Apaga tudo o que o CloudWise guardou neste navegador. */
export function clearAll(): void {
  memory.clear();
  try {
    for (const key of Object.keys(window.localStorage))
      if (key.startsWith(PREFIX)) window.localStorage.removeItem(key);
  } catch {
    // Nada para remover.
  }
}
