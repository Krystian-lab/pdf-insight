import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { downloadResult } from '../lib/download';
import {
  DOCUMENT_TYPE_LABELS,
  formatAmount,
  formatDate,
  formatSeconds,
  languageName,
} from '../lib/format';
import { messages } from '../lib/messages';
import type { AnalysisResult } from '../lib/schema';
import { JsonPreview } from './JsonPreview';

interface Props {
  result: AnalysisResult;
  fromHistory: boolean;
}

type Tab = 'results' | 'json';

export function ResultView({ result, fromHistory }: Props) {
  const [tab, setTab] = useState<Tab>('results');
  const baseId = useId();
  const headingRef = useRef<HTMLHeadingElement>(null);
  const tabRefs = {
    results: useRef<HTMLButtonElement>(null),
    json: useRef<HTMLButtonElement>(null),
  };

  // Po pojawieniu się wyniku przenosimy fokus na nagłówek — czytnik ekranu go odczyta.
  useEffect(() => headingRef.current?.focus(), [result]);

  const onTabKey = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    const next: Tab = tab === 'results' ? 'json' : 'results';
    setTab(next);
    tabRefs[next].current?.focus();
  };

  const { document: doc, meta } = result;
  return (
    <section className="result" aria-labelledby={`${baseId}-heading`}>
      <header className="result__header">
        <div>
          <p className="eyebrow">
            {DOCUMENT_TYPE_LABELS[doc.type]}
            {fromHistory && <span className="badge">{messages.fromHistory}</span>}
          </p>
          <h2 id={`${baseId}-heading`} ref={headingRef} tabIndex={-1} className="result__title">
            {doc.title ?? doc.fileName}
          </h2>
        </div>
        <button type="button" className="btn btn--primary" onClick={() => downloadResult(result)}>
          <svg viewBox="0 0 24 24" aria-hidden="true" className="btn__icon">
            <path
              d="M12 4v12m0 0-4-4m4 4 4-4M4 20h16"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          {messages.download}
        </button>
      </header>

      <div className="tabs" role="tablist" aria-label="Widok wyniku">
        {(['results', 'json'] as const).map((t) => (
          <button
            key={t}
            ref={tabRefs[t]}
            type="button"
            role="tab"
            id={`${baseId}-tab-${t}`}
            aria-selected={tab === t}
            aria-controls={`${baseId}-panel-${t}`}
            tabIndex={tab === t ? 0 : -1}
            className="tabs__tab"
            onClick={() => setTab(t)}
            onKeyDown={onTabKey}
          >
            {t === 'results' ? messages.tabResults : messages.tabJson}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`${baseId}-panel-${tab}`}
        aria-labelledby={`${baseId}-tab-${tab}`}
        className="result__panel"
      >
        {tab === 'json' ? (
          <JsonPreview result={result} />
        ) : (
          <div className="grid">
            {meta && meta.warnings.length > 0 && (
              <Card title="Uwagi" className="card--warning grid__wide">
                <ul className="list">
                  {meta.warnings.map((w, i) => (
                    <li key={`${i}-${w}`}>{w}</li>
                  ))}
                </ul>
              </Card>
            )}

            <Card title="Podsumowanie" className="grid__wide">
              <p className="summary">{result.summary}</p>
            </Card>

            <Card title="Dokument">
              <dl className="facts">
                <Fact label="Plik" value={doc.fileName} />
                <Fact label="Typ" value={DOCUMENT_TYPE_LABELS[doc.type]} />
                <Fact label="Data" value={doc.date ? formatDate(doc.date) : '—'} />
                <Fact label="Język" value={`${languageName(doc.language)} (${doc.language})`} />
                <Fact label="Strony" value={String(doc.pages)} />
                {meta && meta.ocrPages.length > 0 && (
                  <Fact label="OCR" value={`str. ${meta.ocrPages.join(', ')}`} />
                )}
                {meta && <Fact label="Czas analizy" value={formatSeconds(meta.processingMs)} />}
              </dl>
            </Card>

            <Card title="Kluczowe punkty">
              <ol className="list list--numbered">
                {result.keyPoints.map((p, i) => (
                  <li key={`${i}-${p}`}>{p}</li>
                ))}
              </ol>
            </Card>

            <Card title="Organizacje">
              <ItemList items={result.entities.organizations} />
            </Card>

            <Card title="Osoby">
              <ItemList items={result.entities.people} />
            </Card>

            <Card title="Kwoty" className="grid__wide">
              {result.amounts.length === 0 ? (
                <p className="muted">Brak kwot w dokumencie.</p>
              ) : (
                <div className="table-wrap">
                  <table className="table">
                    <caption className="visually-hidden">Kwoty znalezione w dokumencie</caption>
                    <thead>
                      <tr>
                        <th scope="col">Kwota</th>
                        <th scope="col">Waluta</th>
                        <th scope="col">Kontekst</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.amounts.map((a, i) => (
                        <tr key={`${i}-${a.value}-${a.context}`}>
                          <td className="num">{formatAmount(a.value, a.currency)}</td>
                          <td>{a.currency}</td>
                          <td>{a.context}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card title="Daty" className="grid__wide">
              {result.dates.length === 0 ? (
                <p className="muted">Brak dat w dokumencie.</p>
              ) : (
                <div className="table-wrap">
                  <table className="table">
                    <caption className="visually-hidden">Daty znalezione w dokumencie</caption>
                    <thead>
                      <tr>
                        <th scope="col">Data</th>
                        <th scope="col">Kontekst</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.dates.map((d, i) => (
                        <tr key={`${i}-${d.date}-${d.context}`}>
                          <td className="nowrap">
                            <time dateTime={d.date}>{formatDate(d.date)}</time>
                          </td>
                          <td>{d.context}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card title="Słowa kluczowe" className="grid__wide">
              {result.keywords.length === 0 ? (
                <p className="muted">Brak.</p>
              ) : (
                <ul className="chips">
                  {result.keywords.map((k, i) => (
                    <li key={`${i}-${k}`} className="chip">
                      {k}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        )}
      </div>
    </section>
  );
}

function Card({
  title,
  children,
  className = '',
}: {
  title: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <article className={`card ${className}`}>
      <h3 className="card__title">{title}</h3>
      {children}
    </article>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="facts__row">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function ItemList({ items }: { items: string[] }) {
  if (items.length === 0) return <p className="muted">Brak.</p>;
  return (
    <ul className="list">
      {items.map((item, i) => (
        <li key={`${i}-${item}`}>{item}</li>
      ))}
    </ul>
  );
}
