// Licznik zdań — ten sam algorytm co backend/app/sentences.py.
// Zdanie kończy . ! ? lub …, po którym jest biały znak i wielka litera / cyfra / cudzysłów —
// chyba że kropka zamyka skrót stojący zwykle przed nazwą własną („ul. Portowa") albo inicjał.

const ABBREVIATIONS: ReadonlySet<string> = new Set([
  'ul',
  'al',
  'pl',
  'os',
  'dr',
  'prof',
  'mgr',
  'inż',
  'hab',
  'św',
  'gen',
  'płk',
  'mr',
  'mrs',
  'ms',
  'st',
  'no',
  'nr',
]);

const BOUNDARY = /[.!?…]+["'”»)]*\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ0-9„"«(])/gu;
const LAST_WORD = /(\S+)$/u;

function endsWithAbbreviation(fragment: string): boolean {
  const match = LAST_WORD.exec(fragment);
  if (!match?.[1]) return false;
  const word = match[1].replace(/\.+$/u, '').toLowerCase();
  if (word.length === 1 && /\p{L}/u.test(word)) return true; // inicjał, np. „A."
  return ABBREVIATIONS.has(word);
}

export function countSentences(text: string): number {
  const trimmed = text.trim();
  if (!trimmed) return 0;
  let count = 1;
  for (const match of trimmed.matchAll(BOUNDARY)) {
    const before = trimmed.slice(0, match.index + 1);
    if (before.endsWith('.') && endsWithAbbreviation(before)) continue;
    count += 1;
  }
  return count;
}
