import { readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';

// Te same pliki sprawdza backend (pytest) — wspólny kontrakt schematu.
const DIR = resolve(__dirname, '../../shared/fixtures');

export interface Fixture {
  name: string;
  data: unknown;
}

export function loadFixtures(kind: 'valid' | 'invalid'): Fixture[] {
  const dir = join(DIR, kind);
  return readdirSync(dir)
    .filter((f) => f.endsWith('.json'))
    .sort()
    .map((f) => ({
      name: f.replace(/\.json$/, ''),
      data: JSON.parse(readFileSync(join(dir, f), 'utf-8')) as unknown,
    }));
}

export function validResult(): unknown {
  return structuredClone(loadFixtures('valid').find((f) => f.name === 'brief-example')?.data);
}
