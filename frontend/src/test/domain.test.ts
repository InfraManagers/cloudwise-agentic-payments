import { describe, expect, it } from 'vitest';
import { decide } from '../api/simulated';
import { readConfig } from '../config';
import { EXAMPLES, OVERSIZED } from '../domain/examples';
import {
  costPerThousand,
  formatBrl,
  formatUsdc,
  parseBrl,
  parseUsdc,
} from '../domain/money';
import { evaluateRules, requiredAmount } from '../domain/rules';
import { readForm, toForm } from '../pages/AddServer';

describe('dinheiro', () => {
  it('formata e lê sem ponto flutuante', () => {
    expect(formatBrl(72_000)).toBe('R$\u00a0720');
    expect(formatBrl(72_050)).toBe('R$\u00a0720,50');
    expect(formatUsdc('1000000')).toBe('1,00\u00a0USDC');
    expect(formatUsdc('1234567')).toBe('1,234567\u00a0USDC');
    expect(parseBrl('1.234,56')).toBe(123_456);
    expect(parseBrl('900')).toBe(90_000);
    expect(parseUsdc('0,80')).toBe(800_000);
  });
  it.each(['', 'abc', '-1', '1,234', '1.23.4'])(
    'recusa %j como valor em reais',
    (text) => {
      expect(parseBrl(text)).toBeNull();
    },
  );
  it('calcula o indicador principal', () => {
    expect(costPerThousand(90_000, 300_000)).toBe(300);
    expect(costPerThousand(72_000, 300_000)).toBe(240);
    expect(costPerThousand(72_000, 0)).toBeNull();
  });
});

describe('capacidade', () => {
  it('soma 20% ao pico, como o backend', () => {
    expect(requiredAmount(1, 13)).toBe(16);
    expect(requiredAmount(1, 10)).toBe(12);
    expect(requiredAmount(1, 2.5)).toBe(3);
    expect(requiredAmount(16, 4)).toBe(16);
  });
  it('decide os servidores de exemplo', () => {
    const summary = EXAMPLES.map((e) => {
      const d = decide(e.assessment);
      return [
        e.resource_id,
        d.action,
        d.recommended_offer_id,
        d.monthly_savings_brl_cents,
      ];
    });
    expect(summary).toEqual([
      ['blog-04', 'maintain', null, 0],
      ['api-03', 'optimize', 'ec2-08', 12_000],
      ['loja-02', 'optimize', 'ec2-16', 14_000],
      ['web-01', 'optimize', 'ec2-16', 18_000],
    ]);
  });
});

describe('regras de compra', () => {
  const rules = {
    automatic_limit_units: 500_000,
    max_purchase_units: 5_000_000,
    total_budget_units: 6_000_000,
  };
  const none = { confirmed_units: 0, reserved_units: 0 };
  it.each([
    [500_000, 'eligible'],
    [500_001, 'approval_required'],
    [5_000_000, 'approval_required'],
    [5_000_001, 'blocked'],
  ])('%i resulta em %s', (amount, status) => {
    expect(evaluateRules(amount, rules, none).status).toBe(status);
  });
  it('conta o valor gasto e o reservado', () => {
    const used = { confirmed_units: 4_000_000, reserved_units: 1_500_000 };
    expect(evaluateRules(1_000_000, rules, used)).toEqual({
      status: 'blocked',
      reason: 'insufficient_budget',
    });
  });
});

describe('formulário do servidor', () => {
  it('preserva um exemplo na ida e na volta', () => {
    expect(readForm(toForm(OVERSIZED)).server).toEqual(OVERSIZED);
  });
  it('aponta os campos errados', () => {
    const form = { ...toForm(OVERSIZED), name: 'meu servidor', 'memory.peak': '40' };
    const { errors, server } = readForm(form);
    expect(server).toBeNull();
    expect(Object.keys(errors).sort()).toEqual(['memory.peak', 'name']);
  });
});

describe('configuração', () => {
  it('nunca volta para a simulação em silêncio', () => {
    expect(readConfig({})).toEqual({ source: 'simulated' });
    expect(readConfig({ VITE_DATA_SOURCE: 'buyer' })).toMatchObject({
      source: 'invalid',
    });
  });
});
