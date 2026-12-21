import { useCallback, useState } from 'react';
import { createHistoryRepository, type HistoryEntry, type HistoryRepository } from '../lib/history';
import type { AnalysisResult } from '../lib/schema';

const defaultRepository = createHistoryRepository();

/** Stan React zsynchronizowany z repozytorium historii. */
export function useHistory(repository: HistoryRepository = defaultRepository) {
  const [entries, setEntries] = useState<HistoryEntry[]>(() => repository.load());

  const add = useCallback(
    (result: AnalysisResult) => {
      const next = repository.add(result);
      setEntries(next);
      return next[0]?.id ?? null;
    },
    [repository],
  );
  const remove = useCallback((id: string) => setEntries(repository.remove(id)), [repository]);
  const clear = useCallback(() => setEntries(repository.clear()), [repository]);

  return { entries, add, remove, clear };
}
