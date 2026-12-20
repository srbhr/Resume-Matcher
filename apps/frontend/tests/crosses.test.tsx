import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Crosses } from '@/components/ui/crosses';
import { EmptyState } from '@/components/ui/empty-state';
import { PageFrame } from '@/components/ui/page-frame';

/** The cross field: the drawing surface a sheet stands on, never under unbacked text. */
describe('Crosses', () => {
  it('is decorative, static, not printed, and draws in currentColor at a 32px module', () => {
    const { container } = render(<Crosses />);
    const svg = container.querySelector('svg') as SVGElement;
    const pattern = container.querySelector('pattern') as SVGElement;

    expect(svg).toHaveAttribute('aria-hidden', 'true');
    expect(svg).toHaveClass('print:hidden', 'pointer-events-none');
    expect(pattern).toHaveAttribute('width', '32');
    expect(container.querySelector('path')).toHaveAttribute('stroke', 'currentColor');
    // Arms of 7px about the module centre, strokes on whole pixels.
    expect(container.querySelector('path')).toHaveAttribute('d', 'M13 16.5h7M16.5 13v7');
  });

  it('takes another module and gives each field its own pattern id', () => {
    const { container } = render(
      <>
        <Crosses pitch={48} />
        <Crosses />
      </>
    );
    const [a, b] = Array.from(container.querySelectorAll('pattern'));
    expect(a).toHaveAttribute('width', '48');
    expect(a.id).not.toBe(b.id);
  });
});

describe('PageFrame ground', () => {
  const ground = (container: HTMLElement) =>
    (container.firstChild as HTMLElement).querySelector(':scope > svg');

  it('stands every frame on the plus field from md up, unless asked for none', () => {
    const { container, unmount } = render(<PageFrame>content</PageFrame>);
    expect(ground(container)).toHaveClass('hidden', 'md:block', '-z-10', 'text-shade');
    // A 24px module with 5px arms, strokes on whole pixels.
    expect(container.querySelector('pattern')).toHaveAttribute('width', '24');
    expect(container.querySelector('path')).toHaveAttribute('d', 'M10 12.5h5M12.5 10v5');
    unmount();

    const plain = render(<PageFrame ground="none">content</PageFrame>);
    expect(ground(plain.container)).toBeNull();
  });

  it('leaves the frame corners bare: no crop marks (owner decision, 2026-12-14)', () => {
    const { container } = render(<PageFrame>content</PageFrame>);
    // The frame is the ground's last child: nothing is drawn after it at its corners.
    expect((container.firstChild as HTMLElement).lastElementChild).toBe(
      screen.getByText('content')
    );
  });

  it('offers a portrait card width for one focused task', () => {
    render(<PageFrame width="card">content</PageFrame>);
    expect(screen.getByText('content')).toHaveClass('max-w-[42rem]');
  });
});

describe('EmptyState field', () => {
  it('sets the message on a white plate, centred over a field of arrows', () => {
    const { container } = render(
      <EmptyState variant="field" title="No jobs yet" description="Paste a job description." />
    );
    const plate = screen.getByText('No jobs yet').parentElement as HTMLElement;
    expect(plate).toHaveClass('bg-white', 'border-ink', 'shadow-sw-nested');
    expect(plate.parentElement).toHaveClass('items-center', 'justify-center', 'border-ink');
    const field = container.querySelector('svg') as SVGElement;
    expect(field).toHaveClass('-z-10', 'text-shade');
    expect(field).toHaveAttribute('aria-hidden', 'true');
    // Each tile of the field is one arrow: a shaft and a head.
    const arrow = field.querySelectorAll('pattern path');
    expect(arrow[0]).toHaveAttribute('d', 'M13 20.5h12');
    expect(arrow[1]).toHaveAttribute('d', 'M23 17.5l4.5 3-4.5 3z');
  });
});

it.each([6, 6.5])('centres both strokes for an arm of %s', (arm) => {
  const { container } = render(<Crosses arm={arm} />);
  const start = 16.5 - arm / 2;
  expect(container.querySelector('path')).toHaveAttribute(
    'd',
    'M' + start + ' 16.5h' + arm + 'M16.5 ' + start + 'v' + arm
  );
});
