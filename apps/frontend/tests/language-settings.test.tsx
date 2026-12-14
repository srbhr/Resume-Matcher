import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { LanguageSettings } from '@/components/settings/language-settings';

const setContentLanguage = vi.hoisted(() => vi.fn());
const toastError = vi.hoisted(() => vi.fn());

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));
vi.mock('@/components/ui/toast', () => ({ toast: { error: toastError } }));
vi.mock('@/lib/context/language-context', () => ({
  useLanguage: () => ({
    contentLanguage: 'en',
    uiLanguage: 'en',
    setContentLanguage,
    setUiLanguage: vi.fn(),
    languageNames: { en: 'English', es: 'Spanish', fr: 'French' },
    supportedLanguages: ['en', 'es', 'fr'],
    isLoading: false,
  }),
}));

describe('LanguageSettings', () => {
  it('takes one content-language choice at a time', async () => {
    let finish: () => void = () => {};
    setContentLanguage.mockReturnValue(new Promise<void>((resolve) => (finish = resolve)));
    render(<LanguageSettings />);
    const content = within(screen.getByRole('radiogroup', { name: 'settings.contentLanguage' }));

    fireEvent.click(content.getByRole('radio', { name: 'Spanish' }));

    // The first save has not answered: a second choice would race it.
    expect(content.getByRole('radio', { name: 'French' })).toBeDisabled();
    fireEvent.click(content.getByRole('radio', { name: 'French' }));
    expect(setContentLanguage).toHaveBeenCalledTimes(1);
    expect(setContentLanguage).toHaveBeenCalledWith('es');

    finish();
    await waitFor(() => expect(content.getByRole('radio', { name: 'French' })).toBeEnabled());
  });

  it('says so when the content language could not be saved', async () => {
    setContentLanguage.mockRejectedValue(new Error('offline'));
    render(<LanguageSettings />);
    const content = within(screen.getByRole('radiogroup', { name: 'settings.contentLanguage' }));

    fireEvent.click(content.getByRole('radio', { name: 'Spanish' }));

    await waitFor(() =>
      expect(toastError).toHaveBeenCalledWith('settings.contentLanguageSaveFailed')
    );
    // And the choice is open again.
    expect(content.getByRole('radio', { name: 'French' })).toBeEnabled();
  });

  it('shows no failure when the save went through', async () => {
    toastError.mockClear();
    setContentLanguage.mockClear();
    setContentLanguage.mockResolvedValue(undefined);
    render(<LanguageSettings />);
    const content = within(screen.getByRole('radiogroup', { name: 'settings.contentLanguage' }));

    fireEvent.click(content.getByRole('radio', { name: 'Spanish' }));

    await waitFor(() => expect(content.getByRole('radio', { name: 'French' })).toBeEnabled());
    expect(setContentLanguage).toHaveBeenCalledWith('es');
    expect(toastError).not.toHaveBeenCalled();
  });
});
