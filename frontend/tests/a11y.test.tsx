// Automatyczny audyt WCAG 2.x (A i AA) każdego stanu interfejsu przez axe-core.
// Kontrastu axe w jsdom nie liczy (brak renderowania) — kolory sprawdza contrast.test.ts.
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import axe from 'axe-core';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, analyzePdf } from '../src/api/client';
import App from '../src/App';
import type { AnalysisResult } from '../src/lib/schema';
import { validResult } from './fixtures';

vi.mock('../src/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../src/api/client')>();
  return { ...actual, analyzePdf: vi.fn(), warmUpBackend: vi.fn() };
});

const analyze = vi.mocked(analyzePdf);
const pdf = () => new File(['%PDF-1.7 test'], 'umowa.pdf', { type: 'application/pdf' });

async function upload(user: ReturnType<typeof userEvent.setup>) {
  const input = document.querySelector<HTMLInputElement>('input[type="file"]');
  if (!input) throw new Error('brak inputa');
  await user.upload(input, pdf());
}

async function violations(): Promise<string[]> {
  const result = await axe.run(document.body, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
    rules: { 'color-contrast': { enabled: false } },
  });
  return result.violations.map(
    (v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`,
  );
}

describe('WCAG 2.2 AA (axe-core) — każdy stan interfejsu', () => {
  beforeEach(() => {
    analyze.mockReset();
    localStorage.clear();
  });

  it('stan pusty', async () => {
    render(<App />);
    expect(await violations()).toEqual([]);
  });

  it('w trakcie analizy', async () => {
    analyze.mockImplementation(() => new Promise<AnalysisResult>(() => undefined));
    const user = userEvent.setup();
    render(<App />);
    await upload(user);
    await screen.findByRole('heading', { name: 'Wysyłanie pliku…' });
    // Etap ogłasza stały region statusu (WCAG 4.1.3), a nie nagłówek w nowo wstawionej sekcji.
    expect(screen.getByRole('status')).toHaveTextContent('Wysyłanie pliku…');
    expect(await violations()).toEqual([]);
  });

  it('błąd', async () => {
    analyze.mockRejectedValue(new ApiError('AI_TIMEOUT', 'Analiza trwała zbyt długo.', true));
    const user = userEvent.setup();
    render(<App />);
    await upload(user);
    await screen.findByRole('alert');
    expect(await violations()).toEqual([]);
  });

  it('wynik, zakładka JSON i historia', async () => {
    analyze.mockResolvedValue(validResult() as AnalysisResult);
    const user = userEvent.setup();
    render(<App />);
    await upload(user);
    const heading = await screen.findByRole('heading', { name: 'Umowa serwisowa' });
    // Treść modelu oznaczona językiem dokumentu (WCAG 3.1.2), etykiety zostają po polsku.
    expect(heading).toHaveAttribute('lang', 'pl');
    expect(screen.getByRole('status')).toBeEmptyDOMElement();
    expect(await violations()).toEqual([]);
    await user.click(screen.getByRole('tab', { name: 'JSON' }));
    expect(await violations()).toEqual([]);
  });
});
