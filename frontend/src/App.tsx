import { useCallback, useEffect, useReducer, useRef, useState } from 'react';
import { ApiError, analyzePdf, warmUpBackend } from './api/client';
import { HistoryPanel } from './components/HistoryPanel';
import { ResultView } from './components/ResultView';
import { AiNotice, EmptyState, ErrorState, ProcessingState } from './components/StatusViews';
import { UploadZone } from './components/UploadZone';
import { validatePdfFile } from './lib/fileValidation';
import {
  addToHistory,
  clearHistory,
  loadHistory,
  removeFromHistory,
  type HistoryEntry,
} from './lib/history';
import { messages } from './lib/messages';
import type { AnalysisResult } from './lib/schema';

export type ViewState =
  | { status: 'empty' }
  | { status: 'processing'; file: File; stage: 'upload' | 'analysis'; progress: number }
  | { status: 'success'; result: AnalysisResult; entryId: string | null; fromHistory: boolean }
  | { status: 'error'; message: string; retryable: boolean; file: File };

type Action =
  | { type: 'start'; file: File }
  | { type: 'progress'; fraction: number }
  | { type: 'success'; result: AnalysisResult; entryId: string | null; fromHistory: boolean }
  | { type: 'failure'; message: string; retryable: boolean; file: File }
  | { type: 'reset' };

export function reducer(state: ViewState, action: Action): ViewState {
  switch (action.type) {
    case 'start':
      return { status: 'processing', file: action.file, stage: 'upload', progress: 0 };
    case 'progress':
      if (state.status !== 'processing') return state;
      return {
        ...state,
        progress: action.fraction,
        stage: action.fraction >= 1 ? 'analysis' : 'upload',
      };
    case 'success':
      return {
        status: 'success',
        result: action.result,
        entryId: action.entryId,
        fromHistory: action.fromHistory,
      };
    case 'failure':
      return {
        status: 'error',
        message: action.message,
        retryable: action.retryable,
        file: action.file,
      };
    case 'reset':
      return { status: 'empty' };
  }
}

export default function App() {
  const [state, dispatch] = useReducer(reducer, { status: 'empty' });
  const [history, setHistory] = useState<HistoryEntry[]>(() => loadHistory());
  const [rejection, setRejection] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    warmUpBackend();
    return () => abortRef.current?.abort();
  }, []);

  const analyze = useCallback(async (file: File) => {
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
      const result = await analyzePdf(file, {
        signal: controller.signal,
        onUploadProgress: (fraction) => dispatch({ type: 'progress', fraction }),
      });
      const entries = addToHistory(result);
      setHistory(entries);
      dispatch({ type: 'success', result, entryId: entries[0]?.id ?? null, fromHistory: false });
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof ApiError) {
        dispatch({ type: 'failure', message: error.message, retryable: error.retryable, file });
      } else {
        dispatch({ type: 'failure', message: messages.unknownError, retryable: true, file });
      }
    }
  }, []);

  const cancel = () => {
    abortRef.current?.abort();
    dispatch({ type: 'reset' });
  };

  const openFromHistory = (entry: HistoryEntry) => {
    setRejection(null);
    dispatch({ type: 'success', result: entry.result, entryId: entry.id, fromHistory: true });
  };

  const removeEntry = (id: string) => {
    setHistory(removeFromHistory(id));
    if (state.status === 'success' && state.entryId === id && state.fromHistory) {
      dispatch({ type: 'reset' });
    }
  };

  const clearAll = () => {
    setHistory(clearHistory());
    if (state.status === 'success' && state.fromHistory) dispatch({ type: 'reset' });
  };

  const busy = state.status === 'processing';

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Przejdź do treści
      </a>
      <header className="topbar">
        <div className="topbar__inner">
          <span className="logo" aria-hidden="true">
            PDF
          </span>
          <div>
            <h1 className="topbar__title">{messages.appTitle}</h1>
            <p className="topbar__tagline">{messages.appTagline}</p>
          </div>
        </div>
      </header>

      <main id="main" className="layout">
        <div className="layout__main">
          {!busy && (
            <UploadZone
              onFile={(file) => void analyze(file)}
              onReject={setRejection}
              compact={state.status !== 'empty'}
            />
          )}
          {rejection && (
            <p className="inline-error" role="alert">
              {rejection}
            </p>
          )}
          {state.status === 'empty' && <AiNotice />}

          {state.status === 'empty' && <EmptyState />}
          {state.status === 'processing' && (
            <ProcessingState
              fileName={state.file.name}
              stage={state.stage}
              uploadProgress={state.progress}
              onCancel={cancel}
            />
          )}
          {state.status === 'error' && (
            <ErrorState
              message={state.message}
              canRetry={state.retryable}
              onRetry={() => void analyze(state.file)}
              onReset={() => dispatch({ type: 'reset' })}
            />
          )}
          {state.status === 'success' && (
            <ResultView result={state.result} fromHistory={state.fromHistory} />
          )}
          {state.status !== 'empty' && <AiNotice />}
        </div>

        <div className="layout__side">
          <HistoryPanel
            entries={history}
            activeId={state.status === 'success' ? state.entryId : null}
            onOpen={openFromHistory}
            onRemove={removeEntry}
            onClear={clearAll}
          />
        </div>
      </main>

      <footer className="footer">
        <p>
          PDF Insight · analiza: Google Gemini · OCR: Tesseract · wyniki AI mogą zawierać błędy —
          sprawdzaj je w dokumencie źródłowym.
        </p>
      </footer>
    </div>
  );
}
