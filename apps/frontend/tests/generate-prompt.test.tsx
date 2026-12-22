import { render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { GeneratePrompt } from '@/components/builder/generate-prompt';

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

it('swaps the button for one working row while the text is written', async () => {
  const props = { type: 'cover-letter', onGenerate: vi.fn(), isTailoredResume: true } as const;
  const { rerender } = render(<GeneratePrompt {...props} isGenerating={false} />);
  expect(screen.getByRole('button')).toBeEnabled();
  expect(screen.queryByRole('status')).toBeNull();
  rerender(<GeneratePrompt {...props} isGenerating />);
  expect(await screen.findByRole('status')).toHaveTextContent('progress.working.coverLetter');
  expect(screen.queryByRole('button')).toBeNull();
});
