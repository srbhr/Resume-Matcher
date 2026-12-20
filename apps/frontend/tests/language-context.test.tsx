import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { LanguageProvider, useLanguage } from '@/lib/context/language-context';

const api = vi.hoisted(() => ({
  fetchLanguageConfig: vi.fn(),
  updateLanguageConfig: vi.fn(),
}));

vi.mock('@/lib/api/config', () => api);

function Probe() {
  const { contentLanguage, isLoading, setContentLanguage } = useLanguage();
  const [outcome, setOutcome] = useState('idle');
  return (
    <>
      <p>language: {isLoading ? 'loading' : contentLanguage}</p>
      <p>outcome: {outcome}</p>
      <button
        onClick={() =>
          void setContentLanguage('es').then(
            () => setOutcome('saved'),
            (error: Error) => setOutcome(`failed: ${error.message}`)
          )
        }
      >
        Spanish
      </button>
    </>
  );
}

function renderProbe() {
  render(
    <LanguageProvider>
      <Probe />
    </LanguageProvider>
  );
}

describe('LanguageProvider content language', () => {
  beforeEach(() => {
    localStorage.clear();
    api.fetchLanguageConfig.mockResolvedValue({ content_language: 'en' });
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
  });

  it('puts the previous language back and tells the caller when the save fails', async () => {
    api.updateLanguageConfig.mockRejectedValue(new Error('offline'));
    renderProbe();
    await waitFor(() => expect(screen.getByText('language: en')).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: 'Spanish' }));

    await waitFor(() => expect(screen.getByText('outcome: failed: offline')).toBeInTheDocument());
    expect(screen.getByText('language: en')).toBeInTheDocument();
    expect(localStorage.getItem('resume_matcher_content_language')).toBe('en');
  });

  it('keeps the chosen language when the save goes through', async () => {
    api.updateLanguageConfig.mockResolvedValue({ content_language: 'es' });
    renderProbe();
    await waitFor(() => expect(screen.getByText('language: en')).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: 'Spanish' }));

    await waitFor(() => expect(screen.getByText('outcome: saved')).toBeInTheDocument());
    expect(screen.getByText('language: es')).toBeInTheDocument();
  });
});

function UiProbe() {
  const { setUiLanguage } = useLanguage();
  return (
    <>
      <button onClick={() => setUiLanguage('ar')}>Arabic</button>
      <button onClick={() => setUiLanguage('en')}>English</button>
    </>
  );
}

describe('LanguageProvider interface direction', () => {
  beforeEach(() => {
    localStorage.clear();
    api.fetchLanguageConfig.mockResolvedValue({ content_language: 'en' });
    document.documentElement.removeAttribute('dir');
  });

  it('turns the page right to left for Arabic and back for English', async () => {
    render(
      <LanguageProvider>
        <UiProbe />
      </LanguageProvider>
    );
    await waitFor(() => expect(document.documentElement).toHaveAttribute('dir', 'ltr'));

    fireEvent.click(screen.getByRole('button', { name: 'Arabic' }));
    await waitFor(() => expect(document.documentElement).toHaveAttribute('dir', 'rtl'));
    expect(document.documentElement.lang).toBe('ar');

    fireEvent.click(screen.getByRole('button', { name: 'English' }));
    await waitFor(() => expect(document.documentElement).toHaveAttribute('dir', 'ltr'));
  });
});
