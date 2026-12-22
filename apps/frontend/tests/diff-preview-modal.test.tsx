import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { DiffPreviewModal } from '@/components/tailor/diff-preview-modal';
import type {
  ResumeDiffSummary,
  ResumeFieldDiff,
} from '@/components/common/resume_previewer_context';

vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({
    t: (key: string) => key,
  }),
}));

const diffSummary: ResumeDiffSummary = {
  total_changes: 2,
  skills_added: 1,
  skills_removed: 0,
  descriptions_modified: 1,
  certifications_added: 0,
  high_risk_changes: 1,
};

const detailedChanges: ResumeFieldDiff[] = [
  {
    field_path: 'summary',
    field_type: 'summary',
    change_type: 'modified',
    original_value: 'old summary',
    new_value: 'new summary',
    confidence: 'medium',
  },
  {
    field_path: 'additional.technicalSkills',
    field_type: 'skill',
    change_type: 'added',
    new_value: 'Go',
    confidence: 'high',
  },
];

describe('DiffPreviewModal', () => {
  it('renders fallback dialog when diff data is missing', () => {
    const onClose = vi.fn();
    const onConfirm = vi.fn();
    render(<DiffPreviewModal isOpen onClose={onClose} onReject={vi.fn()} onConfirm={onConfirm} />);

    expect(screen.getByText('tailor.missingDiffDialog.title')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'tailor.missingDiffDialog.confirmLabel' }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it('uses the warning Alert for the missing-diff notice without repeating the confirm label', () => {
    render(<DiffPreviewModal isOpen onClose={vi.fn()} onReject={vi.fn()} onConfirm={vi.fn()} />);

    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('tailor.missingDiffDialog.description');
    expect(alert).toHaveAttribute('data-tone', 'warning');
    // The confirm button already carries this text; no second copy as an icon line.
    expect(screen.getAllByText('tailor.missingDiffDialog.confirmLabel')).toHaveLength(1);
  });

  const renderChanges = (props: Partial<React.ComponentProps<typeof DiffPreviewModal>> = {}) =>
    render(
      <DiffPreviewModal
        isOpen
        onClose={vi.fn()}
        onReject={vi.fn()}
        onConfirm={vi.fn()}
        diffSummary={diffSummary}
        detailedChanges={detailedChanges}
        {...props}
      />
    );
  const checkFirst = () => screen.getByRole('region', { name: 'tailor.diffModal.checkTitle' });

  it('puts what needs checking first, then missing keywords, then the other changes', () => {
    renderChanges({ keywordPanel: <p>keywords slot</p> });
    expect(within(checkFirst()).getByText('Go')).toBeInTheDocument();
    expect(within(checkFirst()).queryByText('new summary')).toBeNull();
    // Its mark says check, not the green of something you have.
    const mark = within(checkFirst()).getByRole('listitem').querySelector('.tone-mark');
    expect(mark).toHaveAttribute('data-tone', 'warning');
    // The change to check is not listed a second time under its own kind.
    expect(screen.getAllByText('Go')).toHaveLength(1);
    expect(screen.queryByRole('button', { name: /skillChanges/ })).toBeNull();
    const order = [
      checkFirst(),
      screen.getByText('keywords slot'),
      screen.getByRole('button', { name: /summaryChanges/ }),
    ];
    for (const [i, element] of order.slice(1).entries()) {
      expect(
        order[i].compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING
      ).toBeTruthy();
    }
  });

  it('gathers every warning in the one orange section', () => {
    renderChanges({
      heavyMode: true,
      warnings: ['REFINEMENT_FAILED: kept the previous result'],
      selectionSummary: {
        max_per_entry: 3,
        bullets_before: 9,
        bullets_after: 6,
        trimmed_for_fit: 0,
        scoring: 'llm',
        page_fit: 'fits',
        max_pages: 1,
        final_pages: 2,
        final_check: 'ok',
      },
    });
    for (const text of [
      'tailor.heavyWarning',
      'tailor.diffModal.overLimit',
      'tailor.diffModal.refinementFailed',
    ]) {
      expect(within(checkFirst()).getByText(text)).toBeInTheDocument();
    }
    expect(screen.queryByRole('alert')).toBeNull();
  });

  const markOf = (text: string) =>
    screen.getByText(text).closest('li')!.querySelector('.tone-mark');
  const meter = () =>
    [...document.body.querySelectorAll<HTMLElement>('.step-block')].map((block) => [
      block.dataset.state,
      block.style.flexGrow,
    ]);

  it('marks each change with the round mark of its kind, and an undone one as off', () => {
    renderChanges({
      detailedChanges: [
        ...detailedChanges,
        { ...detailedChanges[1], change_type: 'added', new_value: 'Rust', confidence: 'low' },
        {
          ...detailedChanges[1],
          change_type: 'removed',
          original_value: 'Perl',
          new_value: undefined,
          confidence: 'low',
        },
      ],
    });
    expect(markOf('new summary')).toHaveAttribute('data-tone', 'info');
    expect(markOf('Rust')).toHaveAttribute('data-tone', 'success');
    expect(markOf('Perl')).toHaveAttribute('data-tone', 'error');
    expect(markOf('new summary')).toHaveAttribute('data-size', 'sm');

    fireEvent.click(within(screen.getByText('new summary').closest('li')!).getByRole('button'));
    expect(markOf('new summary')).toHaveAttribute('data-tone', 'off');
  });

  it('draws no tinted box anywhere: the round marks carry the colour', () => {
    renderChanges({ heavyMode: true });
    const dialog = screen.getByRole('dialog');
    expect(dialog.innerHTML).not.toMatch(/-tint/);
    expect(checkFirst().className).not.toMatch(/border|bg-/);
  });

  it('shows how much is kept as a bar: orange to check, green kept, grey undone', () => {
    renderChanges();
    expect(meter()).toEqual([
      ['check', '1'],
      ['done', '1'],
    ]);

    fireEvent.click(within(screen.getByText('new summary').closest('li')!).getByRole('button'));
    expect(meter()).toEqual([
      ['check', '1'],
      ['ahead', '1'],
    ]);
  });

  it('lights a group green while it keeps a change, and leaves an outline once all are undone', () => {
    renderChanges();
    const toggle = screen.getByRole('button', { name: /summaryChanges/ });
    const step = toggle.closest('li')!;
    expect(step).toHaveClass('step-item');
    expect(step).toHaveAttribute('data-state', 'done');
    expect(step.querySelector('.step-mark')).toHaveAttribute('data-state', 'done');

    fireEvent.click(within(screen.getByText('new summary').closest('li')!).getByRole('button'));
    expect(step).not.toHaveAttribute('data-state');
    expect(step.querySelector('.step-mark')).not.toHaveAttribute('data-state');
    expect(toggle).toHaveTextContent('0/1');
  });

  it('reports each undone change, and opens with the ones undone before', () => {
    const onUndoneChange = vi.fn();
    const view = renderChanges({ onUndoneChange });
    fireEvent.click(within(screen.getByText('new summary').closest('li')!).getByRole('button'));
    const [undone] = onUndoneChange.mock.lastCall!;
    expect(undone).toHaveLength(1);
    view.unmount();

    // A review the user comes back to: the same change is still undone, a stale key is dropped.
    onUndoneChange.mockClear();
    renderChanges({ initialUndone: [...undone, 'no longer a change'], onUndoneChange });
    expect(meter()).toEqual([
      ['check', '1'],
      ['ahead', '1'],
    ]);
    fireEvent.click(within(screen.getByText('new summary').closest('li')!).getByRole('button'));
    expect(meter()).toEqual([
      ['check', '1'],
      ['done', '1'],
    ]);
    // Kept again, and the stale key was never carried along: nothing is undone.
    expect(onUndoneChange.mock.calls).toEqual([[[]]]);
  });

  it('names the job a changed line belongs to', () => {
    renderChanges({
      resume: { workExperience: [{ company: 'Acme' }, { company: 'Globex' }] } as never,
      detailedChanges: [
        {
          field_path: 'workExperience[1].description',
          field_type: 'description',
          change_type: 'modified',
          original_value: 'old line',
          new_value: 'new line',
          confidence: 'medium',
        },
      ],
    });
    expect(within(screen.getByText('new line').closest('li')!).getByText('Globex')).toBeVisible();
  });

  it('has nothing to check when no change is risky and nothing went wrong', () => {
    renderChanges({ detailedChanges: [detailedChanges[0]] });
    expect(screen.queryByRole('region', { name: 'tailor.diffModal.checkTitle' })).toBeNull();
  });

  it('opens at the top, not at the first Undo further down', () => {
    renderChanges();
    // Focus on an Undo button would scroll the warnings above it out of a small screen.
    const start = document.activeElement as HTMLElement;
    expect(start.tagName).not.toBe('BUTTON');
    expect(start).toContainElement(checkFirst());
    expect(start).toContainElement(screen.getByRole('list', { name: 'tailor.diffModal.summary' }));
    expect(start).not.toBe(screen.getByRole('dialog'));
  });

  it('counts what changed in one row, without the zeros', () => {
    renderChanges();
    const counts = screen.getByRole('list', { name: 'tailor.diffModal.summary' });
    expect(
      within(counts)
        .getAllByRole('listitem')
        .map((item) => item.textContent)
    ).toEqual([
      '1 tailor.diffModal.toCheck',
      '1 tailor.diffModal.skillsAdded',
      '1 tailor.diffModal.descriptionsModified',
    ]);
  });

  it('marks removed and added text with native del and ins semantics', () => {
    render(
      <DiffPreviewModal
        isOpen
        onClose={vi.fn()}
        onReject={vi.fn()}
        onConfirm={vi.fn()}
        diffSummary={diffSummary}
        detailedChanges={detailedChanges}
      />
    );

    expect(document.body.querySelector('del')).toHaveTextContent('old summary');
    const inserted = [...document.body.querySelectorAll('ins')].map((el) => el.textContent);
    expect(inserted).toEqual(['Go', 'new summary']);
  });

  it('toggles section visibility on header click', () => {
    render(
      <DiffPreviewModal
        isOpen
        onClose={vi.fn()}
        onReject={vi.fn()}
        onConfirm={vi.fn()}
        diffSummary={diffSummary}
        detailedChanges={detailedChanges}
      />
    );

    expect(screen.getByText('new summary')).toBeInTheDocument();
    const toggle = screen.getByRole('button', { name: /tailor\.diffModal\.summaryChanges/i });
    expect(toggle).toHaveAttribute('type', 'button');
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(toggle);
    expect(screen.queryByText('new summary')).not.toBeInTheDocument();
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
  });

  it('fires confirm and reject handlers', () => {
    const onConfirm = vi.fn();
    const onReject = vi.fn();

    render(
      <DiffPreviewModal
        isOpen
        onClose={vi.fn()}
        onReject={onReject}
        onConfirm={onConfirm}
        diffSummary={diffSummary}
        detailedChanges={detailedChanges}
      />
    );

    fireEvent.click(screen.getByRole('button', { name: 'tailor.diffModal.confirmButton' }));
    fireEvent.click(screen.getByRole('button', { name: 'tailor.diffModal.rejectButton' }));

    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onReject).toHaveBeenCalledTimes(1);
  });

  it('pins the confirm error outside the scrolling body', () => {
    render(
      <DiffPreviewModal
        isOpen
        onClose={vi.fn()}
        onReject={vi.fn()}
        onConfirm={vi.fn()}
        diffSummary={diffSummary}
        detailedChanges={detailedChanges}
        errorMessage="Could not save the tailored resume"
      />
    );

    const error = screen.getByText('Could not save the tailored resume');
    expect(error).toBeVisible();
    expect(error.closest('.overflow-y-auto')).toBeNull();
    // The counts are content and still scroll with the body.
    const counts = screen.getByRole('list', { name: 'tailor.diffModal.summary' });
    expect(counts.closest('.overflow-y-auto')).not.toBeNull();
  });
});
