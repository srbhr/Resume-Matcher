import { fireEvent, render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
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
  beforeEach(() => localStorage.clear());

  const sections = [
    section('personalInfo', 'Personal information', 0),
    section('summary', 'Summary', 1, false),
    section('workExperience', 'Experience', 2),
  ];

  it('lists the sections in order and lights a lamp only for those on the page', () => {
    render(<SectionRail sections={sections} onJump={() => {}} />);
    const rail = screen.getByRole('navigation', { name: 'builder.sectionRail' });
    expect(rail).toHaveClass('sticky');
    const cells = within(within(rail).getByRole('list')).getAllByRole('button');
    expect(cells).toHaveLength(3);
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
    expect(name).toHaveClass('truncate', 'w-fit', 'min-w-0');
  });

  /** The rail over a form whose sections start at these heights in a 600px pane. */
  const renderInPane = (tops: Record<string, number>) => {
    const { container } = render(
      <div data-testid="pane">
        <div>
          <SectionRail sections={sections} onJump={() => {}} />
          {sections.map(({ id }) => (
            <div key={id} data-section-id={id} />
          ))}
        </div>
      </div>
    );
    const rect = (top: number, height: number) =>
      ({ top, bottom: top + height, left: 0, right: 0 }) as DOMRect;
    screen.getByRole('navigation').getBoundingClientRect = () => rect(0, 34);
    for (const el of container.querySelectorAll<HTMLElement>('[data-section-id]')) {
      el.getBoundingClientRect = () => rect(tops[el.dataset.sectionId!], 300);
    }
    const pane = screen.getByTestId('pane');
    Object.defineProperties(pane, {
      clientHeight: { value: 600 },
      scrollHeight: { value: 1600 },
    });
    return pane;
  };
  const current = () =>
    screen.getAllByRole('button').filter((cell) => cell.getAttribute('aria-current') === 'true');

  it('lights the section on screen, and only that one, as the editor scrolls', () => {
    const tops = { personalInfo: 50, summary: 400, workExperience: 700 };
    const pane = renderInPane(tops);
    fireEvent.scroll(pane);
    expect(current().map((cell) => cell.textContent)).toEqual(['Personal information']);
    // Its lamp is the bright one; the other visible sections' lamps are the dark ones.
    expect(current()[0].querySelector('.led')).not.toHaveClass('led-idle');
    expect(screen.getByRole('button', { name: 'Experience' }).querySelector('.led')).toHaveClass(
      'led-idle'
    );

    Object.assign(tops, { personalInfo: -600, summary: -300, workExperience: 60 });
    fireEvent.scroll(pane);
    expect(current().map((cell) => cell.textContent)).toEqual(['Experience']);
  });

  it('lights the last section at the end of the form, though it cannot reach the top', () => {
    const pane = renderInPane({ personalInfo: -200, summary: 40, workExperience: 300 });
    pane.scrollTop = 1000;
    fireEvent.scroll(pane);
    expect(current().map((cell) => cell.textContent)).toEqual(['Experience']);
  });

  it('folds away, out of the way of the form, and stays folded on the next visit', () => {
    const { unmount } = render(<SectionRail sections={sections} onJump={() => {}} />);
    const fold = () => screen.getByRole('button', { name: 'builder.sectionRail' });
    expect(fold()).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(fold());
    expect(fold()).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByRole('list')).toBeNull();
    expect(screen.getByRole('navigation')).not.toHaveClass('sticky');
    unmount();

    render(<SectionRail sections={sections} onJump={() => {}} />);
    expect(screen.queryByRole('list')).toBeNull();
    fireEvent.click(fold());
    expect(screen.getByRole('list')).toBeInTheDocument();
  });

  it('lights the first section when the one being read is removed', () => {
    const { rerender } = render(<SectionRail sections={sections} onJump={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'Experience' }));
    rerender(<SectionRail sections={sections.slice(0, 2)} onJump={() => {}} />);
    expect(current().map((cell) => cell.textContent)).toEqual(['Personal information']);
  });

  it('keeps its light while the form is hidden behind the Design tab', () => {
    const pane = renderInPane({ personalInfo: 50, summary: 400, workExperience: 700 });
    fireEvent.scroll(pane);
    expect(current().map((cell) => cell.textContent)).toEqual(['Personal information']);

    // A hidden form has no layout: the rail and every section measure as nothing.
    const nothing = () => ({ top: 0, bottom: 0, left: 0, right: 0 }) as DOMRect;
    screen.getByRole('navigation').getBoundingClientRect = nothing;
    for (const el of pane.querySelectorAll<HTMLElement>('[data-section-id]')) {
      el.getBoundingClientRect = nothing;
    }
    fireEvent.scroll(pane);
    expect(current().map((cell) => cell.textContent)).toEqual(['Personal information']);
  });

  it('lights where the editor is now when unfolded after scrolling while folded', () => {
    const tops = { personalInfo: 50, summary: 400, workExperience: 700 };
    const pane = renderInPane(tops);
    // The unfolded rail is a new element, so every nav measures as the rail does.
    const measure = vi
      .spyOn(HTMLElement.prototype, 'getBoundingClientRect')
      .mockImplementation(function (this: HTMLElement) {
        return { top: 0, bottom: this.tagName === 'NAV' ? 34 : 0, left: 0, right: 0 } as DOMRect;
      });
    const fold = () => screen.getByRole('button', { name: 'builder.sectionRail' });
    fireEvent.scroll(pane);
    fireEvent.click(fold());

    Object.assign(tops, { personalInfo: -600, summary: -300, workExperience: 60 });
    fireEvent.scroll(pane);
    fireEvent.click(fold());

    expect(current().map((cell) => cell.textContent)).toEqual(['Experience']);
    measure.mockRestore();
  });

  it('jumps to the section clicked', () => {
    const onJump = vi.fn();
    render(<SectionRail sections={sections} onJump={onJump} />);
    fireEvent.click(screen.getByRole('button', { name: 'Experience' }));
    expect(onJump).toHaveBeenCalledWith('workExperience');
    expect(screen.getByRole('button', { name: 'Experience' })).toHaveAttribute(
      'aria-current',
      'true'
    );
  });
});
