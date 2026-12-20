import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { DiffPreviewModal } from '@/components/tailor/diff-preview-modal';
import type {
  ResumeDiffSummary,
  ResumeFieldDiff,
} from '@/components/common/resume_previewer_context';

vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({
    t: (key: string, params?: Record<string, unknown>) =>
      params ? `${key} ${JSON.stringify(params)}` : key,
  }),
}));

const diffSummary: ResumeDiffSummary = {
  total_changes: 4,
  skills_added: 1,
  skills_removed: 0,
  descriptions_modified: 2,
  certifications_added: 0,
  high_risk_changes: 0,
};

const summary: ResumeFieldDiff = {
  field_path: 'summary',
  field_type: 'summary',
  change_type: 'modified',
  original_value: 'old summary',
  new_value: 'new summary',
  confidence: 'medium',
};
const skill: ResumeFieldDiff = {
  field_path: 'additional.technicalSkills',
  field_type: 'skill',
  change_type: 'added',
  new_value: 'Go',
  confidence: 'medium',
};
const movedIn: ResumeFieldDiff = {
  field_path: 'workExperience[0].description',
  field_type: 'description',
  change_type: 'added',
  new_value: 'Ran on-call',
  confidence: 'medium',
};
const movedOut: ResumeFieldDiff = {
  ...movedIn,
  change_type: 'removed',
  original_value: 'Ran on-call',
  new_value: undefined,
};
const entry: ResumeFieldDiff = {
  field_path: 'workExperience[1]',
  field_type: 'experience',
  change_type: 'modified',
  original_value: 'Dev | Globex | 2018',
  new_value: 'Dev | Globex | 2019',
  confidence: 'medium',
};

function renderModal(changes: ResumeFieldDiff[], onConfirm = vi.fn()) {
  const view = render(
    <DiffPreviewModal
      isOpen
      onClose={vi.fn()}
      onReject={vi.fn()}
      onConfirm={onConfirm}
      diffSummary={diffSummary}
      detailedChanges={changes}
    />
  );
  return { ...view, onConfirm };
}

const row = (text: string) => screen.getByText(text).closest('div.border') as HTMLElement;
const undoIn = (text: string) =>
  within(row(text)).getByRole('button', { name: 'tailor.diffModal.undo' });

describe('DiffPreviewModal: undo one change', () => {
  it('saves every change when none is undone', () => {
    const { onConfirm } = renderModal([summary, skill]);

    fireEvent.click(screen.getByRole('button', { name: 'tailor.diffModal.confirmButton' }));

    expect(onConfirm).toHaveBeenCalledWith([]);
  });

  it('sends the undone change and counts the kept ones on Save', () => {
    const { onConfirm } = renderModal([summary, skill]);

    fireEvent.click(undoIn('Go'));

    expect(undoIn('Go')).toHaveAttribute('aria-pressed', 'true');
    expect(undoIn('new summary')).toHaveAttribute('aria-pressed', 'false');
    fireEvent.click(screen.getByRole('button', { name: 'tailor.diffModal.saveKept {"count":1}' }));
    expect(onConfirm).toHaveBeenCalledWith([skill]);
  });

  it('keeps a change again when Undo is pressed twice', () => {
    const { onConfirm } = renderModal([summary, skill]);

    fireEvent.click(undoIn('Go'));
    fireEvent.click(undoIn('Go'));
    fireEvent.click(screen.getByRole('button', { name: 'tailor.diffModal.confirmButton' }));

    expect(onConfirm).toHaveBeenCalledWith([]);
  });

  it('undoes both halves of a moved bullet with one key', () => {
    const { onConfirm } = renderModal([summary, movedIn, movedOut]);
    const [first, second] = screen
      .getAllByText('Ran on-call')
      .map((text) => within(text.closest('div.border') as HTMLElement).getByRole('button'));

    fireEvent.click(first);

    expect(second).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(screen.getByRole('button', { name: 'tailor.diffModal.saveKept {"count":1}' }));
    expect(onConfirm).toHaveBeenCalledWith([movedIn, movedOut]);
  });

  it('offers no Undo on a change the server cannot undo alone', () => {
    renderModal([summary, entry]);

    expect(within(row('Dev | Globex | 2019')).queryByRole('button')).toBeNull();
  });

  it('cannot save when every change is undone', () => {
    renderModal([summary, skill]);

    fireEvent.click(undoIn('Go'));
    fireEvent.click(undoIn('new summary'));

    expect(
      screen.getByRole('button', { name: 'tailor.diffModal.saveKept {"count":0}' })
    ).toBeDisabled();
  });

  it('counts only the kept changes once one is undone', () => {
    renderModal([summary, skill]);
    const skillsAdded = () =>
      within(screen.getByText('tailor.diffModal.skillsAdded').parentElement as HTMLElement);

    expect(skillsAdded().getByText('1')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'tailor.diffModal.skillChanges (1)' })).toBeVisible();

    fireEvent.click(undoIn('Go'));

    expect(skillsAdded().getByText('0')).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'tailor.diffModal.skillChanges (0/1)' })
    ).toBeVisible();
  });

  it('keeps a choice whose change is still in a refreshed list, and drops the rest', () => {
    const onConfirm = vi.fn();
    const { rerender } = renderModal([summary, skill], onConfirm);
    fireEvent.click(undoIn('Go'));
    fireEvent.click(undoIn('new summary'));

    const newSummary = { ...summary, new_value: 'newer summary' };
    rerender(
      <DiffPreviewModal
        isOpen
        onClose={vi.fn()}
        onReject={vi.fn()}
        onConfirm={onConfirm}
        diffSummary={diffSummary}
        detailedChanges={[newSummary, { ...skill }]}
      />
    );

    expect(undoIn('Go')).toHaveAttribute('aria-pressed', 'true');
    expect(undoIn('newer summary')).toHaveAttribute('aria-pressed', 'false');
    fireEvent.click(screen.getByRole('button', { name: 'tailor.diffModal.saveKept {"count":1}' }));
    expect(onConfirm).toHaveBeenCalledWith([skill]);
  });
});

it('marks the fit unverified only while the saved selection differs', () => {
  render(
    <DiffPreviewModal
      isOpen
      onClose={vi.fn()}
      onReject={vi.fn()}
      onConfirm={vi.fn()}
      diffSummary={diffSummary}
      detailedChanges={[summary, skill]}
      selectionSummary={{
        max_per_entry: 3,
        bullets_before: 9,
        bullets_after: 6,
        trimmed_for_fit: 0,
        scoring: 'llm',
        page_fit: 'fits',
        final_pages: 1,
      }}
    />
  );
  fireEvent.click(undoIn('Go'));
  expect(screen.getByText(/tailor.pageFit.notRechecked/)).toBeInTheDocument();
  expect(screen.queryByText(/tailor.pageFit.fits/)).toBeNull();
  fireEvent.click(undoIn('Go'));
  expect(screen.getByText(/tailor.pageFit.fits/)).toBeInTheDocument();
});
