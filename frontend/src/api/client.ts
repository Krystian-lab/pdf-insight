// Klient backendu. Frontend nie zna klucza AI — wysyła plik i waliduje odpowiedź (Zod).
import { messages } from '../lib/messages';
import { validateAnalysis, type AnalysisResult } from '../lib/schema';

const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '');
const REQUEST_TIMEOUT_MS = 60_000; // wysyłka pliku + cold start; serwer sam kończy po 28 s

export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly retryable: boolean,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export interface AnalyzeOptions {
  signal?: AbortSignal;
  /** Postęp wysyłania 0–1; po zakończeniu uploadu wywoływane z 1. */
  onUploadProgress?: (fraction: number) => void;
}

interface ErrorBody {
  error?: { code?: unknown; message?: unknown; retryable?: unknown };
}

function parseError(status: number, body: unknown): ApiError {
  const err = (body as ErrorBody | null)?.error;
  if (err && typeof err.code === 'string' && typeof err.message === 'string') {
    return new ApiError(err.code, err.message, err.retryable === true);
  }
  return new ApiError(`HTTP_${status}`, messages.unknownError, status >= 500 || status === 429);
}

/** Wysyła PDF do analizy. XMLHttpRequest zamiast fetch — daje postęp uploadu. */
export function analyzePdf(file: File, options: AnalyzeOptions = {}): Promise<AnalysisResult> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_URL}/api/analyze`);
    xhr.timeout = REQUEST_TIMEOUT_MS;
    xhr.responseType = 'text';

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) options.onUploadProgress?.(event.loaded / event.total);
    };
    xhr.upload.onload = () => options.onUploadProgress?.(1);

    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        // obsłużone niżej
      }
      if (xhr.status < 200 || xhr.status >= 300) {
        reject(parseError(xhr.status, body));
        return;
      }
      const outcome = validateAnalysis(body);
      if (outcome.ok) resolve(outcome.data);
      else reject(new ApiError('INVALID_RESPONSE', messages.invalidResponse, true));
    };
    xhr.onerror = () => reject(new ApiError('NETWORK', messages.networkError, true));
    xhr.ontimeout = () => reject(new ApiError('TIMEOUT', messages.timeoutError, true));
    xhr.onabort = () => reject(new DOMException('Anulowano', 'AbortError'));

    if (options.signal?.aborted) {
      xhr.abort();
      return;
    }
    options.signal?.addEventListener('abort', () => xhr.abort(), { once: true });

    const form = new FormData();
    form.append('file', file, file.name);
    xhr.send(form);
  });
}

/** Budzi kontener Cloud Run, zanim użytkownik wybierze plik (ogranicza cold start). */
export function warmUpBackend(): void {
  if (!API_URL) return;
  fetch(`${API_URL}/api/health`, { method: 'GET', mode: 'cors' }).catch(() => {
    // rozgrzewanie jest opcjonalne — błąd nie ma znaczenia dla użytkownika
  });
}
