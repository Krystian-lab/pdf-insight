// Stan ekranu analizy jako maszyna stanów (unia dyskryminowana + reducer).
// Każdy stan niesie tylko swoje dane — nie da się np. pokazać wyniku bez wyniku albo
// przycisku „Spróbuj ponownie" bez pliku do ponowienia. Reducer jest czystą funkcją: łatwy do testu.
import type { AnalysisResult } from '../lib/schema';

export type ViewState =
  | { status: 'empty' }
  | { status: 'processing'; file: File; stage: 'upload' | 'analysis'; progress: number }
  | { status: 'success'; result: AnalysisResult; entryId: string | null; fromHistory: boolean }
  | { status: 'error'; message: string; retryable: boolean; file: File };

export type AnalysisAction =
  | { type: 'start'; file: File }
  | { type: 'progress'; fraction: number }
  | { type: 'success'; result: AnalysisResult; entryId: string | null; fromHistory: boolean }
  | { type: 'failure'; message: string; retryable: boolean; file: File }
  | { type: 'reset' };

export function analysisReducer(state: ViewState, action: AnalysisAction): ViewState {
  switch (action.type) {
    case 'start':
      return { status: 'processing', file: action.file, stage: 'upload', progress: 0 };
    case 'progress':
      if (state.status !== 'processing') return state;
      return {
        ...state,
        progress: action.fraction,
        stage: action.fraction >= 1 ? 'analysis' : 'upload',
      };
    case 'success':
      return {
        status: 'success',
        result: action.result,
        entryId: action.entryId,
        fromHistory: action.fromHistory,
      };
    case 'failure':
      return {
        status: 'error',
        message: action.message,
        retryable: action.retryable,
        file: action.file,
      };
    case 'reset':
      return { status: 'empty' };
  }
}

export const initialState: ViewState = { status: 'empty' };
