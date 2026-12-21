import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { HistoryPanel } from '../src/components/HistoryPanel';
import type { HistoryEntry } from '../src/lib/history';
import type { AnalysisResult } from '../src/lib/schema';
import { validResult } from './fixtures';

function entry(id: string, title: string): HistoryEntry {
  const result = validResult() as AnalysisResult;
  return {
    id,
    savedAt: 1_766_300_000_000,
    result: { ...result, document: { ...result.document, title, fileName: `${id}.pdf` } },
  };
}

function Harness({ initial }: { initial: HistoryEntry[] }) {
  const [entries, setEntries] = useState(initial);
  return (
    <HistoryPanel
      entries={entries}
      activeId={null}
      onOpen={() => undefined}
      onRemove={(id) => setEntries((all) => all.filter((e) => e.id !== id))}
      onClear={() => setEntries([])}
    />
  );
}

// WCAG 2.4.3: usunięcie elementu z fokusem nie może wyrzucić fokusu na początek strony.
describe('HistoryPanel — fokus po usunięciu', () => {
  it('przechodzi na wpis, który zajął miejsce usuniętego', async () => {
    const user = userEvent.setup();
    render(<Harness initial={[entry('a', 'Pierwsza'), entry('b', 'Druga')]} />);
    await user.click(screen.getByRole('button', { name: 'Usuń z historii: a.pdf' }));
    expect(screen.getByRole('button', { name: /Druga/ })).toHaveFocus();
  });

  it('po usunięciu ostatniego wpisu wraca do poprzedniego', async () => {
    const user = userEvent.setup();
    render(<Harness initial={[entry('a', 'Pierwsza'), entry('b', 'Druga')]} />);
    await user.click(screen.getByRole('button', { name: 'Usuń z historii: b.pdf' }));
    expect(screen.getByRole('button', { name: /Pierwsza/ })).toHaveFocus();
  });

  it('po wyczyszczeniu historii trafia na nagłówek panelu', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    const user = userEvent.setup();
    render(<Harness initial={[entry('a', 'Pierwsza')]} />);
    await user.click(screen.getByRole('button', { name: 'Wyczyść historię' }));
    expect(screen.getByRole('heading', { name: 'Ostatnie analizy' })).toHaveFocus();
  });
});
