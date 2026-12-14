import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { BracketLabel } from '@/components/ui/bracket-label';
import { DotMatrix } from '@/components/ui/dot-matrix';
import { Led } from '@/components/ui/led';
import { Readout } from '@/components/ui/readout';

describe('Readout', () => {
  it('fills the leading positions with unlit 8s drawn by CSS, never as text', () => {
    const { container } = render(<Readout value={1} digits={2} unit="page" />);
    const readout = container.firstChild as HTMLElement;
    expect(readout).toHaveClass('readout');
    expect(readout.querySelector('.readout-value')).toHaveAttribute('data-ghost', '8');
    expect(readout).toHaveTextContent(/^1page$/);
  });

  it('adds no unlit digits when the value already fills them', () => {
    const { container } = render(<Readout value={80} digits={2} label="Zoom" unit="%" />);
    expect(container.querySelector('.readout-value')).not.toHaveAttribute('data-ghost');
    expect(container.firstChild).toHaveTextContent(/^Zoom80%$/);
  });
});

describe('Led', () => {
  it('is a decorative lamp, lit only when on', () => {
    const { container, rerender } = render(<Led on />);
    const led = container.firstChild as HTMLElement;
    expect(led).toHaveAttribute('aria-hidden', 'true');
    expect(led).toHaveAttribute('data-on');
    rerender(<Led on={false} />);
    expect(container.firstChild).not.toHaveAttribute('data-on');
  });
});

describe('BracketLabel', () => {
  it('names the group of controls it brackets by its caption', () => {
    render(
      <BracketLabel label="Margins (mm)" aside={<a href="#reset">Reset margins</a>}>
        <input aria-label="Top" />
      </BracketLabel>
    );
    const group = screen.getByRole('group', { name: 'Margins (mm)' });
    expect(group).toHaveClass('bracket');
    expect(group).toContainElement(screen.getByRole('textbox', { name: 'Top' }));
    expect(screen.getByRole('link', { name: 'Reset margins' })).toBeInTheDocument();
  });
});

describe('DotMatrix', () => {
  it('draws each lit dot of each glyph and reads out as the value', () => {
    render(<DotMatrix value="1." />);
    const svg = screen.getByRole('img', { name: '1.' });
    // '1' lights 10 dots, '.' one.
    expect(svg.querySelectorAll('circle')).toHaveLength(11);
    expect(svg.querySelector('circle')).toHaveAttribute('fill', 'currentColor');
  });

  it('can be read out as a label', () => {
    render(<DotMatrix value="35%" label="35 percent match" />);
    expect(screen.getByRole('img', { name: '35 percent match' })).toBeInTheDocument();
  });

  it('refuses a character it has no glyph for', () => {
    expect(() => render(<DotMatrix value="3a" />)).toThrow('no glyph for "a"');
  });
});
