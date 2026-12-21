// Licznik zdań — ten sam algorytm co backend/app/domain/sentences.py.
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

// Skróty, po których zwykle występuje liczba („tj. 226 935 zł", „ust. 2") — nie kończą zdania,
// gdy następny znak to cyfra.
const NUMBER_ABBREVIATIONS: ReadonlySet<string> = new Set([
  'art',
  'ca',
  'godz',
  'min',
  'mld',
  'mln',
  'ok',
  'par',
  'pkt',
  'poz',
  'pp',
  'p',
  'rozdz',
  's',
  'str',
  'tab',
  'tj',
  'tys',
  'ust',
  'wg',
  'zał',
  'approx',
  'sec',
  'vol',
]);

const BOUNDARY = /[.!?…]+["'”»)]*\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ0-9„"«(])/gu;
const LAST_WORD = /(\S+)$/u;

function endsWithAbbreviation(fragment: string, nextChar: string): boolean {
  const match = LAST_WORD.exec(fragment);
  if (!match?.[1]) return false;
  const word = match[1].replace(/\.+$/u, '').toLowerCase();
  if (NUMBER_ABBREVIATIONS.has(word) && /\d/u.test(nextChar)) return true;
  if (word.length === 1 && /\p{L}/u.test(word)) return true; // inicjał, np. „A."
  return ABBREVIATIONS.has(word);
}

export function countSentences(text: string): number {
  const trimmed = text.trim();
  if (!trimmed) return 0;
  let count = 1;
  for (const match of trimmed.matchAll(BOUNDARY)) {
    const before = trimmed.slice(0, match.index + 1);
    const nextChar = trimmed.charAt(match.index + match[0].length);
    if (before.endsWith('.') && endsWithAbbreviation(before, nextChar)) continue;
    count += 1;
  }
  return count;
}
