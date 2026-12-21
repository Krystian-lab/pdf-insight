import { useEffect, useRef, useState } from 'react';
import { messages } from '../lib/messages';

export function AiNotice() {
  return (
    <aside className="notice" aria-labelledby="ai-notice-title">
      <svg className="notice__icon" viewBox="0 0 24 24" aria-hidden="true">
        <path
          d="M12 8v5m0 3h.01M10.3 3.9 2.5 17.5A2 2 0 0 0 4.2 20.5h15.6a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      </svg>
      <div>
        <h2 id="ai-notice-title" className="notice__title">
          {messages.aiNoticeTitle}
        </h2>
        <p className="notice__body">{messages.aiNotice}</p>
      </div>
    </aside>
  );
}

export function EmptyState() {
  return (
    <section className="card empty" aria-labelledby="empty-title">
      <h2 id="empty-title" className="card__title">
        {messages.emptyTitle}
      </h2>
      <p>{messages.emptyBody}</p>
      <ul className="empty__list">
        {messages.emptyItems.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </section>
  );
}

interface ProcessingProps {
  fileName: string;
  stage: 'upload' | 'analysis';
  uploadProgress: number;
  onCancel: () => void;
}

export function ProcessingState({ fileName, stage, uploadProgress, onCancel }: ProcessingProps) {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = window.setInterval(
      () => setElapsed(Math.floor((Date.now() - started) / 1000)),
      500,
    );
    return () => window.clearInterval(timer);
  }, []);

  // Przycisk wyboru pliku znika z DOM razem z fokusem; bez tego fokus trafiałby na <body>
  // (WCAG 2.4.3). Nagłówek, a nie „Anuluj”, żeby Enter nie przerwał analizy przez przypadek.
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => headingRef.current?.focus(), []);

  const percent = Math.round(uploadProgress * 100);
  return (
    <section className="card processing" aria-labelledby="processing-title">
      <div className="spinner" aria-hidden="true" />
      <h2 id="processing-title" ref={headingRef} tabIndex={-1} className="card__title">
        {stage === 'upload' ? messages.stageUpload : messages.stageAnalysis}
      </h2>
      <p className="processing__file">{fileName}</p>
      {stage === 'upload' ? (
        <progress
          className="progress"
          max={100}
          value={percent}
          aria-label={messages.uploadProgress}
        >
          {percent}%
        </progress>
      ) : (
        <p className="processing__timer">
          <span aria-hidden="true">{elapsed} s</span>
        </p>
      )}
      <p className="muted">{messages.stageHint}</p>
      <button type="button" className="btn" onClick={onCancel}>
        {messages.cancel}
      </button>
    </section>
  );
}

interface ErrorProps {
  message: string;
  canRetry: boolean;
  onRetry: () => void;
  onReset: () => void;
}

export function ErrorState({ message, canRetry, onRetry, onReset }: ErrorProps) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => ref.current?.focus(), []);
  return (
    <section
      ref={ref}
      className="card error"
      role="alert"
      tabIndex={-1}
      aria-labelledby="error-title"
    >
      <h2 id="error-title" className="card__title">
        {messages.errorTitle}
      </h2>
      <p>{message}</p>
      <div className="actions">
        {canRetry && (
          <button type="button" className="btn btn--primary" onClick={onRetry}>
            {messages.retry}
          </button>
        )}
        <button type="button" className="btn" onClick={onReset}>
          {messages.chooseAnother}
        </button>
      </div>
    </section>
  );
}
