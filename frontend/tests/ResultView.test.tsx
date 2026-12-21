import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { ResultView } from '../src/components/ResultView';
import type { AnalysisResult } from '../src/lib/schema';
import { validResult } from './fixtures';

describe('ResultView — zakładki z klawiatury', () => {
  it('strzałki, Home i End przełączają zakładki i fokus', async () => {
    const user = userEvent.setup();
    render(<ResultView result={validResult() as AnalysisResult} fromHistory={false} />);
    const results = screen.getByRole('tab', { name: 'Wyniki' });
    const json = screen.getByRole('tab', { name: 'JSON' });

    results.focus();
    await user.keyboard('{ArrowRight}');
    expect(json).toHaveAttribute('aria-selected', 'true');
    expect(json).toHaveFocus();

    await user.keyboard('{Home}');
    expect(results).toHaveAttribute('aria-selected', 'true');
    expect(results).toHaveFocus();

    await user.keyboard('{End}');
    expect(json).toHaveFocus();
  });

  it('aria-controls wskazuje tylko istniejący panel', () => {
    render(<ResultView result={validResult() as AnalysisResult} fromHistory={false} />);
    for (const tab of screen.getAllByRole('tab')) {
      const controls = tab.getAttribute('aria-controls');
      if (tab.getAttribute('aria-selected') === 'true') {
        expect(controls && document.getElementById(controls)).toBeTruthy();
      } else {
        expect(controls).toBeNull();
      }
    }
  });

  it('Tab z zakładki prowadzi do panelu, a tabele da się przewinąć z klawiatury', async () => {
    const user = userEvent.setup();
    render(<ResultView result={validResult() as AnalysisResult} fromHistory={false} />);
    screen.getByRole('tab', { name: 'Wyniki' }).focus();
    await user.tab();
    expect(screen.getByRole('tabpanel')).toHaveFocus();
    await user.tab();
    expect(screen.getByRole('region', { name: /kwot/i })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole('region', { name: /dat/i })).toHaveFocus();
  });
});
