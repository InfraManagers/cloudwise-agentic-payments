import { expect, it } from 'vitest';
import { readAll } from '../store/limited';

it('lê no máximo dois por vez, repete uma falha e mantém a ordem', async () => {
  let open = 0;
  let most = 0;
  const failed = new Set<number>();
  const read = async (n: number) => {
    most = Math.max(most, ++open);
    await new Promise((resolve) => setTimeout(resolve, 1));
    open--;
    if (n === 5 || (n === 2 && !failed.has(n))) {
      failed.add(n);
      throw new Error('ocupado');
    }
    return n * 10;
  };
  expect(await readAll([1, 2, 3, 4, 5, 6], read, () => true, 1)).toEqual([
    10, 20, 30, 40, 60,
  ]);
  expect(most).toBe(2);
});
