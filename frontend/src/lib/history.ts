// Historia analiz w localStorage (F-09). Zapisujemy tylko wynik JSON, nigdy samego pliku PDF.
import { analysisResultSchema, type AnalysisResult } from './schema';

export const HISTORY_KEY = 'pdf-insight:history:v1';
export const HISTORY_LIMIT = 10;

export interface HistoryEntry {
  id: string;
  savedAt: number;
  result: AnalysisResult;
}

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null; // np. tryb prywatny z zablokowanym storage
  }
}

/** Czyta historię; uszkodzone lub niezgodne ze schematem wpisy są pomijane. */
export function loadHistory(): HistoryEntry[] {
  const raw = storage()?.getItem(HISTORY_KEY);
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

function persist(entries: HistoryEntry[]): HistoryEntry[] {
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
}

function newId(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export function addToHistory(result: AnalysisResult, now: number = Date.now()): HistoryEntry[] {
  const entry: HistoryEntry = { id: newId(), savedAt: now, result };
  return persist([entry, ...loadHistory()].slice(0, HISTORY_LIMIT));
}

export function removeFromHistory(id: string): HistoryEntry[] {
  return persist(loadHistory().filter((e) => e.id !== id));
}

export function clearHistory(): HistoryEntry[] {
  storage()?.removeItem(HISTORY_KEY);
  return [];
}
