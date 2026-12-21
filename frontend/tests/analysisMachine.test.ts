import { describe, expect, it } from 'vitest';
import type { AnalysisResult } from '../src/lib/schema';
import { analysisReducer, initialState, type ViewState } from '../src/state/analysisMachine';
import { validResult } from './fixtures';

const file = new File(['%PDF-1.7'], 'a.pdf', { type: 'application/pdf' });

describe('maszyna stanów analizy', () => {
  it('przechodzi: pusty → wysyłanie → analiza → wynik', () => {
    let state: ViewState = analysisReducer(initialState, { type: 'start', file });
    expect(state).toMatchObject({ status: 'processing', stage: 'upload', progress: 0 });
    state = analysisReducer(state, { type: 'progress', fraction: 0.5 });
    expect(state).toMatchObject({ stage: 'upload', progress: 0.5 });
    state = analysisReducer(state, { type: 'progress', fraction: 1 });
    expect(state).toMatchObject({ stage: 'analysis' });
    const result = validResult() as AnalysisResult;
    state = analysisReducer(state, { type: 'success', result, entryId: 'x', fromHistory: false });
    expect(state).toEqual({ status: 'success', result, entryId: 'x', fromHistory: false });
  });

  it('ignoruje postęp, gdy nic się nie wysyła (np. po anulowaniu)', () => {
    expect(analysisReducer(initialState, { type: 'progress', fraction: 1 })).toBe(initialState);
  });

  it('błąd zapamiętuje plik do ponowienia', () => {
    const state = analysisReducer(initialState, {
      type: 'failure',
      message: 'x',
      retryable: true,
      file,
    });
    expect(state).toMatchObject({ status: 'error', retryable: true, file });
  });
});
