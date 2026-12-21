// Historia analiz (F-09) — wzorzec Repository. Zapisujemy tylko wynik JSON, nigdy pliku PDF.
// Komponenty znają interfejs HistoryRepository, a nie localStorage: magazyn jest wstrzykiwany
// (w testach — pamięć), a walidacja Zod chroni przed uszkodzonymi lub starymi wpisami.
import { analysisResultSchema, type AnalysisResult } from './schema';

export const HISTORY_KEY = 'pdf-insight:history:v1';
export const HISTORY_LIMIT = 10;

export interface HistoryEntry {
  id: string;
  savedAt: number;
  result: AnalysisResult;
}

export interface HistoryRepository {
  load(): HistoryEntry[];
  add(result: AnalysisResult, now?: number): HistoryEntry[];
  remove(id: string): HistoryEntry[];
  clear(): HistoryEntry[];
}

/** Magazyn przeglądarki albo null (np. tryb prywatny z zablokowanym storage). */
export type StorageProvider = () => Storage | null;

const browserStorage: StorageProvider = () => {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
};

function newId(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function parseEntries(raw: string | null | undefined): HistoryEntry[] {
  if (!raw) return [];
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!Array.isArray(parsed)) return [];
  const entries: HistoryEntry[] = [];
  for (const item of parsed as unknown[]) {
    if (typeof item !== 'object' || item === null) continue;
    const { id, savedAt, result } = item as Record<string, unknown>;
    const check = analysisResultSchema.safeParse(result);
    if (typeof id === 'string' && typeof savedAt === 'number' && check.success) {
      entries.push({ id, savedAt, result: check.data });
    }
  }
  return entries.slice(0, HISTORY_LIMIT);
}

export function createHistoryRepository(
  storage: StorageProvider = browserStorage,
): HistoryRepository {
  const load = () => parseEntries(storage()?.getItem(HISTORY_KEY));

  const persist = (entries: HistoryEntry[]): HistoryEntry[] => {
    const store = storage();
    if (!store) return entries;
    let toSave = entries;
    // Przy przepełnieniu usuwamy najstarsze wpisy, aż zapis się zmieści.
    while (toSave.length > 0) {
      try {
        store.setItem(HISTORY_KEY, JSON.stringify(toSave));
        return toSave;
      } catch {
        toSave = toSave.slice(0, -1);
      }
    }
    store.removeItem(HISTORY_KEY);
    return [];
  };

  return {
    load,
    add(result, now = Date.now()) {
      const entry: HistoryEntry = { id: newId(), savedAt: now, result };
      return persist([entry, ...load()].slice(0, HISTORY_LIMIT));
    },
    remove(id) {
      return persist(load().filter((e) => e.id !== id));
    },
    clear() {
      storage()?.removeItem(HISTORY_KEY);
      return [];
    },
  };
}
