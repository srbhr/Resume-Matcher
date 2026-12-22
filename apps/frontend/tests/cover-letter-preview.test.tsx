import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { CoverLetterPreview } from '@/components/builder/cover-letter-preview';

vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({ t: (key: string) => key, locale: 'en' }),
}));

describe('CoverLetterPreview', () => {
  it('keeps the name on its own line under the sign-off', () => {
    render(
      <CoverLetterPreview
        content={'Dear team,\n\nI build APIs.\n\nSincerely,\nSam Rivera'}
        personalInfo={{ name: 'Sam Rivera' }}
      />
    );
    const signOff = screen.getByText(/Sincerely,/);
    expect(signOff.textContent).toBe('Sincerely,\nSam Rivera');
    expect(signOff).toHaveClass('whitespace-pre-line');
  });
});
