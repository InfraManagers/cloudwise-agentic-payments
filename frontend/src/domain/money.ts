const DECIMALS = 6;
const UNIT = 10n ** BigInt(DECIMALS);

const reais = new Intl.NumberFormat('pt-BR', {
  style: 'currency',
  currency: 'BRL',
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
});
const integer = new Intl.NumberFormat('pt-BR');

const reaisAndCents = new Intl.NumberFormat('pt-BR', {
  style: 'currency',
  currency: 'BRL',
});

/** 72000 -> "R$ 720"; 72050 -> "R$ 720,50". O espaço nunca quebra a linha. */
export function formatBrl(cents: number): string {
  return cents % 100 === 0 ? reais.format(cents / 100) : formatBrlExact(cents);
}

export const formatBrlExact = (cents: number): string =>
  reaisAndCents.format(cents / 100);

export const formatInteger = (value: number): string => integer.format(value);

/** "1000000" -> "1,00 USDC". Mostra mais casas só quando existem. */
export function formatUsdc(units: string | number): string {
  return `${unitsToDecimal(units)}\u00a0USDC`;
}

export function unitsToDecimal(units: string | number): string {
  const value = BigInt(units);
  const fraction = (value % UNIT).toString().padStart(DECIMALS, '0');
  return `${integer.format(value / UNIT)},${fraction.replace(/0{1,4}$/, '')}`;
}

/**
 * Lê "1.234,56", "1234,5" ou "1234.5" como inteiro com o número dado de casas,
 * sem usar ponto flutuante. Devolve nulo para qualquer outra coisa.
 */
export function parseDecimal(text: string, decimals: number): number | null {
  const clean = text.trim().replace(/^R\$\s*/, '');
  const match =
    /^(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?$/.exec(clean) ?? /^(\d+)\.(\d+)$/.exec(clean);
  if (!match?.[1]) return null;
  const fraction = match[2] ?? '';
  if (fraction.length > decimals) return null;
  const value = Number(match[1].replace(/\./g, '') + fraction.padEnd(decimals, '0'));
  return Number.isSafeInteger(value) ? value : null;
}

export const parseBrl = (text: string): number | null => parseDecimal(text, 2);
export const parseUsdc = (text: string): number | null => parseDecimal(text, DECIMALS);

/** Custo por mil pedidos, em centavos de real. É o indicador principal do projeto. */
export function costPerThousand(costCents: number, requests: number): number | null {
  return requests > 0 ? Math.round((costCents * 1000) / requests) : null;
}
