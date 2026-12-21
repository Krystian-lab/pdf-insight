import { useEffect, useRef } from 'react';
import { DOCUMENT_TYPE_LABELS, formatDateTime } from '../lib/format';
import type { HistoryEntry } from '../lib/history';
import { messages } from '../lib/messages';

interface Props {
  entries: HistoryEntry[];
  activeId: string | null;
  onOpen: (entry: HistoryEntry) => void;
  onRemove: (id: string) => void;
  onClear: () => void;
}

export function HistoryPanel({ entries, activeId, onOpen, onRemove, onClear }: Props) {
  // Usunięty przycisk zabiera fokus do <body>, a użytkownik klawiatury traci miejsce (WCAG 2.4.3).
  // Po usunięciu fokus idzie na wpis, który zajął jego miejsce, albo na nagłówek panelu.
  // Ref, nie stan: wystarczy zapamiętać pozycję do chwili, gdy przyjdzie nowa lista wpisów.
  const focusIndex = useRef<number | null>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const index = focusIndex.current;
    if (index === null) return;
    focusIndex.current = null;
    const buttons = listRef.current?.querySelectorAll<HTMLButtonElement>('.history__open');
    const target = buttons?.[Math.min(index, buttons.length - 1)];
    (target ?? titleRef.current)?.focus();
  }, [entries]);

  return (
    <aside className="card history" aria-labelledby="history-title">
      <div className="history__header">
        <h2 id="history-title" ref={titleRef} tabIndex={-1} className="card__title">
          {messages.historyTitle}
        </h2>
        {entries.length > 0 && (
          <button
            type="button"
            className="btn btn--link"
            onClick={() => {
              if (window.confirm(messages.historyClearConfirm)) {
                onClear();
                focusIndex.current = 0;
              }
            }}
          >
            {messages.historyClear}
          </button>
        )}
      </div>
      {entries.length === 0 ? (
        <p className="muted">{messages.historyEmpty}</p>
      ) : (
        <ul className="history__list" ref={listRef}>
          {entries.map((entry, index) => {
            const { document: doc } = entry.result;
            return (
              <li key={entry.id} className="history__item">
                <button
                  type="button"
                  className="history__open"
                  aria-current={entry.id === activeId ? 'true' : undefined}
                  onClick={() => onOpen(entry)}
                >
                  {/* Nazwa jest obcinana wielokropkiem — pełna w podpowiedzi. */}
                  <span
                    className="history__name"
                    title={doc.title ?? doc.fileName}
                    lang={doc.language}
                  >
                    {doc.title ?? doc.fileName}
                  </span>
                  <span className="history__meta">
                    {DOCUMENT_TYPE_LABELS[doc.type]} · {formatDateTime(entry.savedAt)}
                  </span>
                </button>
                <button
                  type="button"
                  className="icon-btn"
                  onClick={() => {
                    onRemove(entry.id);
                    focusIndex.current = index;
                  }}
                  aria-label={`${messages.historyRemove}: ${doc.fileName}`}
                  title={messages.historyRemove}
                >
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path
                      d="M6 6l12 12M18 6 6 18"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                    />
                  </svg>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </aside>
  );
}
