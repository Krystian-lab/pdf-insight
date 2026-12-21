import { useEffect, useRef } from 'react';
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

  // Plik upuszczony obok strefy (albo w trakcie analizy, gdy strefa jest ukryta) przeglądarka
  // otworzyłaby zamiast aplikacji — tracąc wynik. Strefa obsługuje drop sama, tu go tylko blokujemy.
  useEffect(() => {
    const block = (event: DragEvent) => event.preventDefault();
    window.addEventListener('dragover', block);
    window.addEventListener('drop', block);
    return () => {
      window.removeEventListener('dragover', block);
      window.removeEventListener('drop', block);
    };
  }, []);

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

  // Po anulowaniu widok ładowania znika razem z fokusem; oddajemy go przyciskowi wyboru pliku.
  // Sukces i błąd same przenoszą fokus (nagłówek wyniku, komunikat błędu).
  const uploadButton = useRef<HTMLButtonElement>(null);
  const previousStatus = useRef(state.status);
  useEffect(() => {
    const wasProcessing = previousStatus.current === 'processing';
    previousStatus.current = state.status;
    if (wasProcessing && state.status === 'empty') uploadButton.current?.focus();
  }, [state.status]);

  const busy = state.status === 'processing';
  // Stały region statusu (WCAG 4.1.3): czytnik ekranu ogłasza etap analizy. Musi istnieć w DOM
  // przed zmianą treści, dlatego nie jest częścią widoku ładowania, który dopiero się pojawia.
  const statusText =
    state.status === 'processing'
      ? state.stage === 'upload'
        ? messages.stageUpload
        : messages.stageAnalysis
      : '';

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        {messages.skipLink}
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
        <p className="visually-hidden" role="status">
          {statusText}
        </p>
        <div className="layout__main">
          {state.status === 'empty' && <AiNotice />}
          {!busy && (
            <UploadZone
              onFile={(file) => void start(file)}
              onReject={setRejection}
              compact={state.status !== 'empty'}
              buttonRef={uploadButton}
            />
          )}
          {rejection && (
            <p className="inline-error" role="alert">
              {rejection}
            </p>
          )}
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
        <p>{messages.footer}</p>
      </footer>
    </div>
  );
}
