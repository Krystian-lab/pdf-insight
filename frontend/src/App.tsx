import { useEffect } from 'react';
import { warmUpBackend } from './api/client';
import { HistoryPanel } from './components/HistoryPanel';
import { ResultView } from './components/ResultView';
import { AiNotice, EmptyState, ErrorState, ProcessingState } from './components/StatusViews';
import { UploadZone } from './components/UploadZone';
import { useAnalysis } from './hooks/useAnalysis';
import { useHistory } from './hooks/useHistory';
import type { HistoryEntry } from './lib/history';
import { messages } from './lib/messages';

// App tylko składa hooki z widokami: logika analizy siedzi w useAnalysis, historia w useHistory.
export default function App() {
  const history = useHistory();
  const { state, rejection, setRejection, start, cancel, reset, show } = useAnalysis({
    onSuccess: history.add,
  });

  useEffect(() => warmUpBackend(), []);

  const openFromHistory = (entry: HistoryEntry) => show(entry.result, entry.id);
  const viewingFromHistory = state.status === 'success' && state.fromHistory;

  const removeEntry = (id: string) => {
    history.remove(id);
    if (viewingFromHistory && state.entryId === id) reset();
  };

  const clearAll = () => {
    history.clear();
    if (viewingFromHistory) reset();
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
              onFile={(file) => void start(file)}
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
              onRetry={() => void start(state.file)}
              onReset={reset}
            />
          )}
          {state.status === 'success' && (
            <ResultView result={state.result} fromHistory={state.fromHistory} />
          )}
          {state.status !== 'empty' && <AiNotice />}
        </div>

        <div className="layout__side">
          <HistoryPanel
            entries={history.entries}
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
