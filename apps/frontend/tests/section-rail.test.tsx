import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { SectionRail } from '@/components/builder/section-rail';
import type { SectionMeta } from '@/components/dashboard/resume-component';

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

const section = (id: string, displayName: string, order: number, isVisible = true) =>
  ({
    id,
    key: id,
    displayName,
    sectionType: 'text',
    isDefault: true,
    isVisible,
    order,
  }) as SectionMeta;

describe('SectionRail', () => {
  const sections = [
    section('personalInfo', 'Personal information', 0),
    section('summary', 'Summary', 1, false),
    section('workExperience', 'Experience', 2),
  ];

  it('numbers the sections and lights a lamp only for those on the page', () => {
    render(<SectionRail sections={sections} onJump={() => {}} />);
    const rail = screen.getByRole('navigation', { name: 'builder.sectionRail' });
    expect(rail).toHaveClass('sticky', 'top-0');
    const cells = within(rail).getAllByRole('button');
    expect(cells.map((cell) => cell.textContent?.slice(0, 2))).toEqual(['01', '02', '03']);
    expect(cells[0].querySelector('.led')).toHaveAttribute('data-on');
    expect(cells[1].querySelector('.led')).not.toHaveAttribute('data-on');
    // The hidden state is read out, not left to the lamp.
    expect(cells[1]).toHaveAccessibleName('Summary, builder.sectionHeader.hiddenFromPdfTag');
    expect(cells[2]).toHaveAccessibleName('Experience');
  });

  it('cuts a long name at the end of its own text, aligned with the page', () => {
    // A section name is resume text: in an Arabic interface an English name is cut at
    // its right end ("Skills & Aw…"), not its left, and still sits at the cell's start.
    render(<SectionRail sections={sections} onJump={() => {}} />);
    const name = screen.getByText('Experience');

    expect(name).toHaveAttribute('dir', 'auto');
    // Its box fits the text and sits at the column's start, whatever the text's direction.
    expect(name).toHaveClass('truncate', 'w-fit', 'max-w-full', 'self-start');
  });

  it('jumps to the section clicked', () => {
    const onJump = vi.fn();
    render(<SectionRail sections={sections} onJump={onJump} />);
    fireEvent.click(screen.getByRole('button', { name: 'Experience' }));
    expect(onJump).toHaveBeenCalledWith('workExperience');
  });
});
