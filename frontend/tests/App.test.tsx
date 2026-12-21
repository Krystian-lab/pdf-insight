import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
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

async function upload(user: ReturnType<typeof userEvent.setup>, file: File = pdf()) {
  const input = document.querySelector<HTMLInputElement>('input[type="file"]');
  if (!input) throw new Error('brak inputa');
  await user.upload(input, file);
}

describe('App — stany interfejsu', () => {
  beforeEach(() => {
    analyze.mockReset();
  });

  it('plik upuszczony poza strefą nie otwiera się w przeglądarce', () => {
    render(<App />);
    // fireEvent zwraca false, gdy aplikacja wywołała preventDefault()
    expect(fireEvent.dragOver(document.body)).toBe(false);
    expect(fireEvent.drop(document.body)).toBe(false);
    expect(analyze).not.toHaveBeenCalled();
  });

  it('stan pusty: strefa uploadu, informacja o AI i opis wyniku', () => {
    render(<App />);
    expect(screen.getByRole('button', { name: 'Wybierz plik z dysku' })).toBeInTheDocument();
    expect(screen.getByText('Twój plik trafi do zewnętrznego API AI')).toBeInTheDocument();
    expect(screen.getByText('Nic jeszcze nie przeanalizowano')).toBeInTheDocument();
  });

  it('ładowanie → wynik → zapis w historii', async () => {
    let finish: (r: AnalysisResult) => void = () => undefined;
    analyze.mockImplementation(() => new Promise<AnalysisResult>((resolve) => (finish = resolve)));
    const user = userEvent.setup();
    render(<App />);
    await upload(user);

    expect(await screen.findByRole('heading', { name: 'Wysyłanie pliku…' })).toBeInTheDocument();
    finish(validResult() as AnalysisResult);

    expect(await screen.findByRole('heading', { name: 'Umowa serwisowa' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pobierz JSON' })).toBeInTheDocument();
    expect(screen.getByText(/Umowa określa zasady serwisu/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Umowa serwisowa.*Umowa ·/ })).toBeInTheDocument();
  });

  it('zakładka JSON pokazuje surowy wynik', async () => {
    analyze.mockResolvedValue(validResult() as AnalysisResult);
    const user = userEvent.setup();
    render(<App />);
    await upload(user);
    await user.click(await screen.findByRole('tab', { name: 'JSON' }));
    expect(screen.getByLabelText('Podgląd JSON')).toHaveTextContent('"fileName": "umowa.pdf"');
  });

  it('błąd z opcją ponowienia — ponowienie wysyła ten sam plik', async () => {
    analyze
      .mockRejectedValueOnce(new ApiError('AI_TIMEOUT', 'Analiza trwała zbyt długo.', true))
      .mockResolvedValueOnce(validResult() as AnalysisResult);
    const user = userEvent.setup();
    render(<App />);
    const file = pdf();
    await upload(user, file);

    expect(await screen.findByRole('alert')).toHaveTextContent('Analiza trwała zbyt długo.');
    await user.click(screen.getByRole('button', { name: 'Spróbuj ponownie' }));

    await waitFor(() => expect(analyze).toHaveBeenCalledTimes(2));
    expect(analyze.mock.calls[1]?.[0]).toBe(file);
    expect(await screen.findByRole('heading', { name: 'Umowa serwisowa' })).toBeInTheDocument();
  });

  it('błąd nieodwracalny nie pokazuje „Spróbuj ponownie"', async () => {
    analyze.mockRejectedValue(new ApiError('NOT_A_PDF', 'To nie jest plik PDF.', false));
    const user = userEvent.setup();
    render(<App />);
    await upload(user);
    await screen.findByRole('alert');
    expect(screen.queryByRole('button', { name: 'Spróbuj ponownie' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Wybierz inny plik' }));
    expect(screen.getByText('Nic jeszcze nie przeanalizowano')).toBeInTheDocument();
  });

  it('odrzuca plik, który nie jest PDF, bez wysyłania', async () => {
    const user = userEvent.setup({ applyAccept: false });
    render(<App />);
    await upload(user, new File(['abc'], 'obraz.png', { type: 'image/png' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('To nie jest plik PDF');
    expect(analyze).not.toHaveBeenCalled();
  });

  // WCAG 2.4.3: przycisk wyboru pliku znika z DOM, więc fokus musi trafić gdzieś sensownie.
  it('fokus: na start analizy nagłówek etapu, po anulowaniu przycisk wyboru pliku', async () => {
    analyze.mockImplementation(() => new Promise<AnalysisResult>(() => undefined));
    const user = userEvent.setup();
    render(<App />);
    await upload(user);
    expect(await screen.findByRole('heading', { name: 'Wysyłanie pliku…' })).toHaveFocus();
    await user.click(screen.getByRole('button', { name: 'Anuluj' }));
    expect(screen.getByRole('button', { name: 'Wybierz plik z dysku' })).toHaveFocus();
  });
});
