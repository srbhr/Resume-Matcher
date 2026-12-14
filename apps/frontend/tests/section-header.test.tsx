import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { SectionHeader } from '@/components/builder/section-header';
import type { SectionMeta } from '@/components/dashboard/resume-component';

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

const section = (overrides: Partial<SectionMeta>): SectionMeta =>
  ({
    id: 'summary',
    key: 'summary',
    displayName: 'Summary',
    sectionType: 'text',
    isDefault: true,
    isVisible: true,
    order: 1,
    ...overrides,
  }) as SectionMeta;

const renderHeader = (meta: SectionMeta) => {
  const handlers = {
    onRename: vi.fn(),
    onDelete: vi.fn(),
    onMoveUp: vi.fn(),
    onMoveDown: vi.fn(),
    onToggleVisibility: vi.fn(),
  };
  render(<SectionHeader section={meta} {...handlers} isFirst={false} isLast={false} canDelete />);
  return handlers;
};

describe('SectionHeader visibility controls', () => {
  it.each([true, false])(
    'gives a default section one visibility toggle with a static name (visible: %s)',
    (isVisible) => {
      const { onToggleVisibility } = renderHeader(section({ isVisible }));

      const toggles = screen.getAllByRole('button', { name: 'builder.sectionHeader.hideSection' });
      expect(toggles).toHaveLength(1);
      expect(toggles[0]).toHaveAttribute('aria-pressed', String(!isVisible));
      expect(
        screen.queryByRole('button', { name: 'builder.sectionHeader.showSection' })
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole('button', { name: 'builder.sectionHeader.deleteSection' })
      ).not.toBeInTheDocument();

      fireEvent.click(toggles[0]);
      expect(onToggleVisibility).toHaveBeenCalledTimes(1);
    }
  );

  it('keeps the confirmed delete for custom sections', () => {
    const { onToggleVisibility, onDelete } = renderHeader(
      section({ id: 'custom_1', key: 'custom_1', displayName: 'Talks', isDefault: false })
    );

    fireEvent.click(screen.getByRole('button', { name: 'builder.sectionHeader.deleteSection' }));
    expect(onToggleVisibility).not.toHaveBeenCalled();
    expect(onDelete).not.toHaveBeenCalled();
    expect(screen.getByText('builder.sectionHeader.deleteTitle')).toBeInTheDocument();
  });
});

describe('SectionHeader control spacing', () => {
  it('keeps a gap-3 between the icon controls so 44px hit areas never overlap', () => {
    renderHeader(
      section({ id: 'custom_1', key: 'custom_1', displayName: 'Talks', isDefault: false })
    );

    const strip = screen.getByRole('button', { name: 'builder.sectionHeader.deleteSection' })
      .parentElement as HTMLElement;
    expect(strip).toHaveClass('gap-3');
    // Five controls plus gaps must wrap on narrow widths instead of overflowing.
    expect(strip.parentElement).toHaveClass('flex-wrap', 'gap-y-2');
  });

  it('spaces the rename Save and Cancel controls the same way', () => {
    renderHeader(section({}));

    fireEvent.click(screen.getByRole('button', { name: 'builder.sectionHeader.renameSection' }));
    const save = screen.getByRole('button', { name: 'common.save' });
    expect(save.parentElement).toHaveClass('gap-3');
  });
});

describe('SectionHeader move hints', () => {
  it.each([
    [false, false],
    [true, false],
    [false, true],
  ])(
    'hints Move up and Move down on the buttons themselves (first: %s, last: %s)',
    async (isFirst, isLast) => {
      const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
      render(
        <SectionHeader
          section={section({})}
          onRename={vi.fn()}
          onDelete={vi.fn()}
          onMoveUp={vi.fn()}
          onMoveDown={vi.fn()}
          onToggleVisibility={vi.fn()}
          isFirst={isFirst}
          isLast={isLast}
          canDelete
        />
      );
      await new Promise((resolve) => setTimeout(resolve, 0));

      for (const trigger of document.querySelectorAll('[data-slot="tooltip-trigger"]')) {
        expect(trigger.tagName).toBe('BUTTON');
        expect(trigger).toHaveAccessibleName();
      }
      expect(screen.getByRole('button', { name: 'builder.sectionHeader.moveUp' })).toHaveProperty(
        'disabled',
        isFirst
      );
      expect(screen.getByRole('button', { name: 'builder.sectionHeader.moveDown' })).toHaveProperty(
        'disabled',
        isLast
      );
      expect(warn.mock.calls.map(String).filter((c) => c.includes('[ui-sdk]'))).toEqual([]);
      warn.mockRestore();
    }
  );
});
