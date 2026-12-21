import { describe, expect, it } from 'vitest';
import { analysisResultSchema, validateAnalysis } from '../src/lib/schema';
import { countSentences } from '../src/lib/sentences';
import { loadFixtures, validResult } from './fixtures';

describe('schemat wyniku — wspólne fixtures z backendem', () => {
  const valid = loadFixtures('valid');
  const invalid = loadFixtures('invalid');

  it('ma wystarczająco przypadków', () => {
    expect(valid.length).toBeGreaterThanOrEqual(3);
    expect(invalid.length).toBeGreaterThanOrEqual(10);
  });

  it.each(valid.map((f) => [f.name, f.data] as const))('akceptuje: %s', (_, data) => {
    const result = validateAnalysis(data);
    expect(result.ok, result.ok ? '' : result.issues.join('\n')).toBe(true);
  });

  it.each(invalid.map((f) => [f.name, f.data] as const))('odrzuca: %s', (_, data) => {
    expect(validateAnalysis(data).ok).toBe(false);
  });
});

describe('reguły schematu', () => {
  it('zwraca czytelne ścieżki błędów', () => {
    const data = validResult() as { amounts: { currency: string }[] };
    data.amounts[0]!.currency = 'zł';
    const result = validateAnalysis(data);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.issues[0]).toMatch(/^amounts\.0\.currency: waluta/);
  });

  it('meta jest opcjonalne, a nieznane pola są pomijane', () => {
    const data = { ...(validResult() as object), extra: 1 };
    const parsed = analysisResultSchema.parse(data);
    expect(parsed).not.toHaveProperty('extra');
    expect(parsed.meta).toBeUndefined();
  });

  it('odrzuca nieistniejącą datę w document.date', () => {
    const data = validResult() as { document: { date: string } };
    data.document.date = '2026-13-01';
    expect(validateAnalysis(data).ok).toBe(false);
  });

  it('odrzuca kwotę NaN/Infinity', () => {
    const data = validResult() as { amounts: { value: number }[] };
    data.amounts[0]!.value = Number.POSITIVE_INFINITY;
    expect(validateAnalysis(data).ok).toBe(false);
  });
});

describe('countSentences — zgodny z backend/app/domain/sentences.py', () => {
  it.each([
    ['', 0],
    ['Jedno zdanie bez kropki', 1],
    ['Pierwsze. Drugie! Trzecie?', 3],
    ['Umowę podpisała A. Kowalczyk. Siedziba: ul. Portowa 18. Koniec.', 3],
    ['Zawarta 12.03.2026 r. w Gdańsku. Kwota 184 500,00 zł. Tak.', 3],
    ['Firma Przykład sp. z o.o. świadczy usługi. Dr Nowak to potwierdza.', 2],
    ['He said „Yes.” Then left.', 2],
    [
      'Wynagrodzenie wynosi 184 500,00 zł netto, tj. 226 935,00 zł brutto. Abonament wynosi ok. 12 300 zł. Zmiana § 5 ust. 2 umowy. Spotkanie o godz. 10:00. Koniec.',
      5,
    ],
    ['Kosztuje 5 zł. 3 osoby się zgodziły.', 2],
  ] as const)('%s → %i', (text, expected) => {
    expect(countSentences(text)).toBe(expected);
  });
});
