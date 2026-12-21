import { useCallback, useEffect, useReducer, useRef, useState } from 'react';
import { ApiError, analyzePdf, type AnalyzeOptions } from '../api/client';
import { validatePdfFile } from '../lib/fileValidation';
import { messages } from '../lib/messages';
import type { AnalysisResult } from '../lib/schema';
import { analysisReducer, initialState } from '../state/analysisMachine';

export type AnalyzeFn = (file: File, options: AnalyzeOptions) => Promise<AnalysisResult>;

interface Options {
  /** Wywoływane po udanej analizie; zwraca id wpisu historii (albo null). */
  onSuccess: (result: AnalysisResult) => string | null;
  /** Wstrzykiwany klient API — domyślnie backend; w testach atrapa. */
  analyze?: AnalyzeFn;
}

/** Cykl życia jednej analizy: walidacja pliku, wysyłka z postępem, anulowanie, błędy. */
export function useAnalysis({ onSuccess, analyze = analyzePdf }: Options) {
  const [state, dispatch] = useReducer(analysisReducer, initialState);
  const [rejection, setRejection] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  const start = useCallback(
    async (file: File) => {
      setRejection(null);
      const check = await validatePdfFile(file);
      if (!check.ok) {
        setRejection(check.message);
        return;
      }

      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      dispatch({ type: 'start', file });

      try {
        const result = await analyze(file, {
          signal: controller.signal,
          onUploadProgress: (fraction) => dispatch({ type: 'progress', fraction }),
        });
        const entryId = onSuccess(result);
        dispatch({ type: 'success', result, entryId, fromHistory: false });
      } catch (error) {
        if (controller.signal.aborted) return;
        const { message, retryable } =
          error instanceof ApiError ? error : { message: messages.unknownError, retryable: true };
        dispatch({ type: 'failure', message, retryable, file });
      }
    },
    [analyze, onSuccess],
  );

  const cancel = useCallback(() => {
    abortRef.current?.abort();
    dispatch({ type: 'reset' });
  }, []);

  const reset = useCallback(() => dispatch({ type: 'reset' }), []);

  const show = useCallback((result: AnalysisResult, entryId: string) => {
    setRejection(null);
    dispatch({ type: 'success', result, entryId, fromHistory: true });
  }, []);

  return { state, rejection, setRejection, start, cancel, reset, show };
}
