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
    const other: Tab = tab === 'results' ? 'json' : 'results';
    const targets: Partial<Record<string, Tab>> = {
      ArrowLeft: other,
      ArrowRight: other,
      Home: 'results',
      End: 'json',
    };
    const next = targets[event.key];
    if (!next) return;
    event.preventDefault();
    setTab(next);
    tabRefs[next].current?.focus();
  };

  const { document: doc, meta } = result;
  // Treść od modelu jest w języku dokumentu, interfejs po polsku (WCAG 3.1.2 „język części”):
  // czytnik ekranu przełącza wymowę, np. dla umowy po angielsku.
  const lang = doc.language;
  return (
    <section className="result" aria-labelledby={`${baseId}-heading`}>
      <header className="result__header">
        <div>
          <p className="eyebrow">
            {DOCUMENT_TYPE_LABELS[doc.type]}
            {fromHistory && <span className="badge">{messages.fromHistory}</span>}
          </p>
          <h2
            id={`${baseId}-heading`}
            ref={headingRef}
            tabIndex={-1}
            className="result__title"
            lang={lang}
          >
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

      <div className="tabs" role="tablist" aria-label={messages.tabsLabel}>
        {(['results', 'json'] as const).map((t) => (
          <button
            key={t}
            ref={tabRefs[t]}
            type="button"
            role="tab"
            id={`${baseId}-tab-${t}`}
            aria-selected={tab === t}
            // Renderujemy tylko aktywny panel — nieaktywna zakładka nie wskazuje elementu,
            // którego nie ma w DOM.
            aria-controls={tab === t ? `${baseId}-panel-${t}` : undefined}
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
        // Panel wyników nie ma własnych kontrolek, więc bez tabIndex Tab przeskakiwał z zakładek
        // od razu do historii (wzorzec zakładek WAI-ARIA APG).
        tabIndex={0}
      >
        {tab === 'json' ? (
          <JsonPreview result={result} />
        ) : (
          <div className="grid">
            {meta && meta.warnings.length > 0 && (
              <Card title={messages.cardWarnings} className="card--warning grid__wide">
                <ul className="list">
                  {meta.warnings.map((w, i) => (
                    <li key={`${i}-${w}`}>{w}</li>
                  ))}
                </ul>
              </Card>
            )}

            <Card title={messages.cardSummary} className="grid__wide">
              <p className="summary" lang={lang}>
                {result.summary}
              </p>
            </Card>

            <Card title={messages.cardDocument}>
              <dl className="facts">
                <Fact label={messages.factFile} value={doc.fileName} />
                <Fact label={messages.factType} value={DOCUMENT_TYPE_LABELS[doc.type]} />
                <Fact label={messages.factDate} value={doc.date ? formatDate(doc.date) : '—'} />
                <Fact
                  label={messages.factLanguage}
                  value={`${languageName(doc.language)} (${doc.language})`}
                />
                <Fact label={messages.factPages} value={String(doc.pages)} />
                {meta && meta.ocrPages.length > 0 && (
                  <Fact
                    label={messages.factOcr}
                    value={`${messages.factOcrPages} ${meta.ocrPages.join(', ')}`}
                  />
                )}
                {meta && (
                  <Fact label={messages.factTime} value={formatSeconds(meta.processingMs)} />
                )}
              </dl>
            </Card>

            <Card title={messages.cardKeyPoints}>
              <ol className="list list--numbered" lang={lang}>
                {result.keyPoints.map((p, i) => (
                  <li key={`${i}-${p}`}>{p}</li>
                ))}
              </ol>
            </Card>

            <Card title={messages.cardOrganizations}>
              <ItemList items={result.entities.organizations} />
            </Card>

            <Card title={messages.cardPeople}>
              <ItemList items={result.entities.people} />
            </Card>

            <Card title={messages.cardAmounts} className="grid__wide">
              {result.amounts.length === 0 ? (
                <p className="muted">{messages.noAmounts}</p>
              ) : (
                // Na wąskim ekranie tabela przewija się w poziomie; region z fokusem pozwala
                // przewinąć ją strzałkami (WCAG 2.1.1).
                <div
                  className="table-wrap"
                  role="region"
                  aria-label={messages.amountsCaption}
                  tabIndex={0}
                >
                  <table className="table">
                    <caption className="visually-hidden">{messages.amountsCaption}</caption>
                    <thead>
                      <tr>
                        <th scope="col">{messages.colAmount}</th>
                        <th scope="col">{messages.colCurrency}</th>
                        <th scope="col">{messages.colContext}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.amounts.map((a, i) => (
                        <tr key={`${i}-${a.value}-${a.context}`}>
                          <td className="num">{formatAmount(a.value, a.currency)}</td>
                          <td>{a.currency}</td>
                          <td lang={lang}>{a.context}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card title={messages.cardDates} className="grid__wide">
              {result.dates.length === 0 ? (
                <p className="muted">{messages.noDates}</p>
              ) : (
                <div
                  className="table-wrap"
                  role="region"
                  aria-label={messages.datesCaption}
                  tabIndex={0}
                >
                  <table className="table">
                    <caption className="visually-hidden">{messages.datesCaption}</caption>
                    <thead>
                      <tr>
                        <th scope="col">{messages.colDate}</th>
                        <th scope="col">{messages.colContext}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.dates.map((d, i) => (
                        <tr key={`${i}-${d.date}-${d.context}`}>
                          <td className="nowrap">
                            <time dateTime={d.date}>{formatDate(d.date)}</time>
                          </td>
                          <td lang={lang}>{d.context}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card title={messages.cardKeywords} className="grid__wide">
              {result.keywords.length === 0 ? (
                <p className="muted">{messages.none}</p>
              ) : (
                <ul className="chips" lang={lang}>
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
  if (items.length === 0) return <p className="muted">{messages.none}</p>;
  return (
    <ul className="list">
      {items.map((item, i) => (
        <li key={`${i}-${item}`}>{item}</li>
      ))}
    </ul>
  );
}
