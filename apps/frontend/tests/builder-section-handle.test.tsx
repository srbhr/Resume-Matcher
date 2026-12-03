import { render, screen } from '@testing-library/react';
import { DndContext } from '@dnd-kit/core';
import { SortableContext } from '@dnd-kit/sortable';
import { describe, expect, it, vi } from 'vitest';
import { DraggableSectionWrapper } from '@/components/builder/draggable-section-wrapper';

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

const renderSection = (disabled = false) =>
  render(
    <DndContext>
      <SortableContext items={['summary']}>
        <DraggableSectionWrapper id="summary" disabled={disabled}>
          <p>Summary</p>
        </DraggableSectionWrapper>
      </SortableContext>
    </DndContext>
  );

describe('section drag handle', () => {
  it('is named in the UI language, once, by its hint', () => {
    renderSection();
    const handle = screen.getByRole('button', { name: 'builder.sectionHeader.dragSection' });
    expect(handle).not.toHaveAttribute('title');
    expect(handle).not.toHaveAccessibleDescription(/builder\.sectionHeader\.dragSection/);
  });

  it('is absent from a section that cannot move (personal info)', () => {
    renderSection(true);
    expect(
      screen.queryByRole('button', { name: 'builder.sectionHeader.dragSection' })
    ).not.toBeInTheDocument();
  });
});
