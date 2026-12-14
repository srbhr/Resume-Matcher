import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { FeaturePromptEditor } from '@/components/settings/feature-prompt-editor';

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

function editor(saving: boolean) {
  return (
    <FeaturePromptEditor
      id="cover-letter-prompt"
      value="Write {resume_data}"
      placeholder="Built-in"
      missing={null}
      saving={saving}
      onChange={vi.fn()}
      onSave={vi.fn()}
      onReset={vi.fn()}
    />
  );
}

describe('FeaturePromptEditor', () => {
  it('holds the prompt still while it saves, and keeps it focusable', () => {
    const { rerender } = render(editor(false));
    const field = screen.getByRole('textbox', {
      name: 'settings.contentGeneration.customPromptLabel',
    });
    expect(field).not.toHaveAttribute('readonly');

    rerender(editor(true));

    // The save's answer replaces the text, so typing now would be lost.
    expect(field).toHaveAttribute('readonly');
    expect(field).toBeEnabled();
  });
});
