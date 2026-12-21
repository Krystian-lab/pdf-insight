import { beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonFileName, toJson } from '../src/lib/download';
import { MAX_FILE_BYTES, validatePdfFile } from '../src/lib/fileValidation';
import { formatAmount, formatDate } from '../src/lib/format';
import { HISTORY_KEY, HISTORY_LIMIT, createHistoryRepository } from '../src/lib/history';
import type { AnalysisResult } from '../src/lib/schema';
import { validResult } from './fixtures';

const pdf = (name = 'umowa.pdf', type = 'application/pdf', body = '%PDF-1.7\n...') =>
  new File([body], name, { type });

describe('validatePdfFile', () => {
  it('akceptuje PDF', async () => {
    expect(await validatePdfFile(pdf())).toEqual({ ok: true });
  });
  it('akceptuje PDF bez typu MIME po rozszerzeniu', async () => {
    expect((await validatePdfFile(pdf('a.PDF', ''))).ok).toBe(true);
  });
  it('odrzuca inny typ', async () => {
    expect((await validatePdfFile(pdf('a.png', 'image/png'))).ok).toBe(false);
  });
  it('odrzuca plik z rozszerzeniem .pdf bez sygnatury %PDF-', async () => {
    const result = await validatePdfFile(pdf('fake.pdf', 'application/pdf', 'PK zip'));
    expect(result).toEqual({ ok: false, message: expect.stringContaining('nie jest plik PDF') });
  });
  it('odrzuca pusty plik', async () => {
    expect((await validatePdfFile(pdf('a.pdf', 'application/pdf', ''))).ok).toBe(false);
  });
  it('odrzuca plik > 10 MB', async () => {
    const big = pdf();
    Object.defineProperty(big, 'size', { value: MAX_FILE_BYTES + 1 });
    const result = await validatePdfFile(big);
    expect(result).toEqual({ ok: false, message: expect.stringContaining('10 MB') });
  });
});

describe('historia w localStorage', () => {
  const result = () => validResult() as AnalysisResult;
  const repo = createHistoryRepository();

  beforeEach(() => localStorage.clear());

  it('zapisuje najnowszy wpis na początku', () => {
    repo.add(result(), 1);
    const second = { ...result(), document: { ...result().document, fileName: 'b.pdf' } };
    const entries = repo.add(second, 2);
    expect(entries.map((e) => e.result.document.fileName)).toEqual(['b.pdf', 'umowa.pdf']);
    expect(repo.load()).toHaveLength(2);
  });

  it(`trzyma maksymalnie ${HISTORY_LIMIT} wpisów`, () => {
    for (let i = 0; i < HISTORY_LIMIT + 3; i += 1) repo.add(result(), i);
    expect(repo.load()).toHaveLength(HISTORY_LIMIT);
  });

  it('pomija uszkodzone wpisy i zepsuty JSON', () => {
    localStorage.setItem(
      HISTORY_KEY,
      JSON.stringify([{ id: 'x', savedAt: 1, result: { summary: 'zepsute' } }, 'śmieci']),
    );
    expect(repo.load()).toEqual([]);
    localStorage.setItem(HISTORY_KEY, '{nie json');
    expect(repo.load()).toEqual([]);
  });

  it('usuwa pojedynczy wpis i czyści całość', () => {
    const [entry] = repo.add(result());
    repo.add(result());
    expect(repo.remove(entry!.id)).toHaveLength(1);
    repo.clear();
    expect(repo.load()).toEqual([]);
  });

  it('przy przepełnieniu usuwa najstarsze wpisy', () => {
    for (let i = 0; i < 3; i += 1) repo.add(result(), i);
    const original = Storage.prototype.setItem;
    const spy = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(function (
      this: Storage,
      key: string,
      value: string,
    ) {
      if ((JSON.parse(value) as unknown[]).length > 2) {
        throw new DOMException('pełno', 'QuotaExceededError');
      }
      original.call(this, key, value);
    });
    const entries = repo.add(result(), 9);
    spy.mockRestore();
    expect(entries).toHaveLength(2);
    expect(entries[0]?.savedAt).toBe(9);
  });
});

describe('repozytorium historii z wstrzykniętym magazynem', () => {
  it('działa na dowolnym Storage i bez magazynu', () => {
    const memory = new Map<string, string>();
    const storage = {
      getItem: (k: string) => memory.get(k) ?? null,
      setItem: (k: string, v: string) => void memory.set(k, v),
      removeItem: (k: string) => void memory.delete(k),
    } as Storage;
    const repo = createHistoryRepository(() => storage);
    repo.add(validResult() as AnalysisResult);
    expect(repo.load()).toHaveLength(1);
    expect(memory.has(HISTORY_KEY)).toBe(true);

    const noStorage = createHistoryRepository(() => null);
    expect(noStorage.add(validResult() as AnalysisResult)).toHaveLength(1);
    expect(noStorage.load()).toEqual([]);
  });
});

describe('formatowanie i pobieranie', () => {
  it('nazwa pliku JSON', () => {
    expect(jsonFileName('Umowa 14/2026.pdf')).toBe('Umowa_14_2026.insight.json');
    expect(jsonFileName('.pdf')).toBe('dokument.insight.json');
  });
  it('JSON do pobrania to dokładnie zwalidowany obiekt', () => {
    const r = validResult() as AnalysisResult;
    expect(JSON.parse(toJson(r))).toEqual(r);
  });
  it('kwoty i daty po polsku', () => {
    expect(formatAmount(184500, 'PLN').replace(/\s/g, ' ')).toBe('184 500,00 zł');
    expect(formatDate('2026-03-12')).toBe('12 marca 2026');
  });
});
