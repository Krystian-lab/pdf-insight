import { useEffect, useState } from 'react';
import { toJson } from '../lib/download';
import { messages } from '../lib/messages';
import type { AnalysisResult } from '../lib/schema';

export function JsonPreview({ result }: { result: AnalysisResult }) {
  const [copied, setCopied] = useState(false);
  const json = toJson(result);

  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), 2000);
    return () => window.clearTimeout(timer);
  }, [copied]);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(json);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="json">
      <div className="json__toolbar">
        <button type="button" className="btn btn--small" onClick={() => void copy()}>
          {copied ? messages.copied : messages.copy}
        </button>
        <span className="visually-hidden" aria-live="polite">
          {copied ? messages.copied : ''}
        </span>
      </div>
      {/* Tekst renderowany jako zwykły węzeł tekstowy — bez interpretacji HTML. */}
      <div className="json__code" role="region" aria-label={messages.jsonRegion} tabIndex={0}>
        <pre>
          <code>{json}</code>
        </pre>
      </div>
    </div>
  );
}
