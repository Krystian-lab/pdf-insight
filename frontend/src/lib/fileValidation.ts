import { MAX_FILE_MB, messages } from './messages';

export const MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024;
const PDF_SIGNATURE = '%PDF-';
const PDF_MIME = new Set(['application/pdf', 'application/x-pdf']);
// Część systemów nie podaje typu MIME — wtedy decyduje rozszerzenie (i sygnatura niżej).
const UNKNOWN_MIME = new Set(['', 'application/octet-stream']);

export type FileCheck = { ok: true } | { ok: false; message: string };

/** Szybka walidacja w przeglądarce. Backend i tak sprawdza plik ponownie. */
export async function validatePdfFile(file: File): Promise<FileCheck> {
  const typeOk =
    PDF_MIME.has(file.type) || (UNKNOWN_MIME.has(file.type) && /\.pdf$/i.test(file.name));
  if (!typeOk) return { ok: false, message: messages.fileNotPdf };
  if (file.size === 0) return { ok: false, message: messages.fileEmpty };
  if (file.size > MAX_FILE_BYTES) return { ok: false, message: messages.fileTooLarge };

  // Sygnatura %PDF- w pierwszym kilobajcie — chroni przed plikami z podmienionym rozszerzeniem.
  const head = new Uint8Array(await file.slice(0, 1024).arrayBuffer());
  const text = String.fromCharCode(...head);
  if (!text.includes(PDF_SIGNATURE)) return { ok: false, message: messages.fileNotPdf };

  return { ok: true };
}
