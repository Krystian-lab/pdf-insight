// WCAG 1.4.3 i 1.4.11: kontrast par kolorów z styles.css w obu motywach. axe w jsdom tego nie
// sprawdza, więc liczymy wzór z WCAG wprost na tokenach CSS.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

// Testy uruchamia `npm test` z katalogu frontend/.
const css = readFileSync(resolve(process.cwd(), 'src/styles.css'), 'utf8');
const darkStart = css.indexOf('@media (prefers-color-scheme: dark)');

function tokens(block: string): Record<string, string> {
  return Object.fromEntries(
    [...block.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})/g)].map((m) => [m[1] ?? '', m[2] ?? '']),
  );
}

const light = tokens(css.slice(0, darkStart));
const dark = {
  ...light,
  ...tokens(css.slice(darkStart, css.indexOf('}', css.indexOf('}', darkStart) + 1))),
};

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * (r ?? 0) + 0.7152 * (g ?? 0) + 0.0722 * (b ?? 0);
}

function ratio(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return ((hi ?? 0) + 0.05) / ((lo ?? 0) + 0.05);
}

// [kolor, tło, minimum]: tekst 4,5:1, obramowanie kontrolek i obrys fokusu 3:1.
const PAIRS: [string, string, number][] = [
  ['text', 'bg', 4.5],
  ['text', 'surface', 4.5],
  ['muted', 'bg', 4.5],
  ['muted', 'surface', 4.5],
  ['muted', 'surface-2', 4.5],
  ['on-primary', 'primary', 4.5],
  ['on-primary', 'primary-hover', 4.5],
  ['primary', 'surface', 4.5],
  ['danger', 'danger-bg', 4.5],
  ['danger', 'surface', 4.5],
  ['warning', 'warning-bg', 4.5],
  ['chip-text', 'chip', 4.5],
  ['focus', 'bg', 3],
  ['focus', 'surface', 3],
  ['control-border', 'surface', 3],
  ['control-border', 'bg', 3],
];

describe.each([
  ['jasny', light],
  ['ciemny', dark],
])('kontrast WCAG AA — motyw %s', (_, theme) => {
  it.each(PAIRS)('%s na %s ≥ %s:1', (fg, bg, min) => {
    const a = theme[fg];
    const b = theme[bg];
    expect(a && b).toBeTruthy();
    expect(ratio(a ?? '', b ?? '')).toBeGreaterThanOrEqual(min);
  });
});
