// Kontrakt wyniku analizy (sekcja 04 briefu). Reguły muszą być zgodne z backend/app/domain/schema.py —
// pilnują tego wspólne pliki shared/fixtures sprawdzane w Vitest i pytest.
import { z } from 'zod';
import { CURRENCY_CODES, DOCUMENT_TYPES, LANGUAGE_CODES } from './isoCodes';
import { countSentences } from './sentences';

const nonEmpty = z.string().trim().min(1, 'pole nie może być puste');

const isoDate = z
  .string()
  .regex(/^\d{4}-\d{2}-\d{2}$/, 'data musi mieć format RRRR-MM-DD')
  .refine((value) => {
    const [y, m, d] = value.split('-').map(Number) as [number, number, number];
    const date = new Date(Date.UTC(y, m - 1, d));
    return date.getUTCFullYear() === y && date.getUTCMonth() === m - 1 && date.getUTCDate() === d;
  }, 'nieistniejąca data');

const language = z
  .string()
  .refine((v) => LANGUAGE_CODES.has(v), 'język musi być kodem ISO 639-1, np. "pl"');

const currency = z
  .string()
  .refine((v) => CURRENCY_CODES.has(v), 'waluta musi być kodem ISO 4217, np. "PLN"');

const summary = z.string().refine((v) => {
  const n = countSentences(v);
  return n >= 3 && n <= 5;
}, 'podsumowanie musi mieć 3–5 zdań');

export const documentInfoSchema = z.object({
  fileName: nonEmpty,
  pages: z.number().int().min(1),
  language,
  type: z.enum(DOCUMENT_TYPES),
  title: nonEmpty.nullable(),
  date: isoDate.nullable(),
});

export const amountSchema = z.object({
  value: z.number().nonnegative(),
  currency,
  context: nonEmpty,
});

export const dateItemSchema = z.object({
  date: isoDate,
  context: nonEmpty,
});

export const metaSchema = z.object({
  model: z.string(),
  ocrPages: z.array(z.number().int()),
  skippedPages: z.array(z.number().int()),
  chunks: z.number().int().min(1),
  processingMs: z.number().int().nonnegative(),
  warnings: z.array(z.string()),
});

export const analysisResultSchema = z.object({
  document: documentInfoSchema,
  summary,
  keyPoints: z.array(nonEmpty).min(3).max(7),
  entities: z.object({
    organizations: z.array(nonEmpty),
    people: z.array(nonEmpty),
  }),
  amounts: z.array(amountSchema),
  dates: z.array(dateItemSchema),
  keywords: z.array(nonEmpty),
  meta: metaSchema.nullish(),
});

export type AnalysisResult = z.infer<typeof analysisResultSchema>;
export type Amount = z.infer<typeof amountSchema>;
export type DateItem = z.infer<typeof dateItemSchema>;
export type DocumentType = (typeof DOCUMENT_TYPES)[number];

export type ValidationOutcome =
  { ok: true; data: AnalysisResult } | { ok: false; issues: string[] };

export function validateAnalysis(input: unknown): ValidationOutcome {
  const parsed = analysisResultSchema.safeParse(input);
  if (parsed.success) return { ok: true, data: parsed.data };
  return {
    ok: false,
    issues: parsed.error.issues.map((i) => `${i.path.join('.') || '(root)'}: ${i.message}`),
  };
}
