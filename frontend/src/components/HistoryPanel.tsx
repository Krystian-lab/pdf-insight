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
  return (
    <aside className="card history" aria-labelledby="history-title">
      <div className="history__header">
        <h2 id="history-title" className="card__title">
          {messages.historyTitle}
        </h2>
        {entries.length > 0 && (
          <button
            type="button"
            className="btn btn--link"
            onClick={() => {
              if (window.confirm(messages.historyClearConfirm)) onClear();
            }}
          >
            {messages.historyClear}
          </button>
        )}
      </div>
      {entries.length === 0 ? (
        <p className="muted">{messages.historyEmpty}</p>
      ) : (
        <ul className="history__list">
          {entries.map((entry) => {
            const { document: doc } = entry.result;
            return (
              <li key={entry.id} className="history__item">
                <button
                  type="button"
                  className="history__open"
                  aria-current={entry.id === activeId ? 'true' : undefined}
                  onClick={() => onOpen(entry)}
                >
                  <span className="history__name">{doc.title ?? doc.fileName}</span>
                  <span className="history__meta">
                    {DOCUMENT_TYPE_LABELS[doc.type]} · {formatDateTime(entry.savedAt)}
                  </span>
                </button>
                <button
                  type="button"
                  className="icon-btn"
                  onClick={() => onRemove(entry.id)}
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
